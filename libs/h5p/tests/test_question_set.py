"""FR-V-14: the B7 question-set writer. Made-up test data; no .h5p file is written to disk."""

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from h5p import Question, QuestionSet, write_question_set

ROOT = Path(__file__).resolve().parents[3]


def _question(**changes: Any) -> Question:
    values: dict[str, Any] = {
        "text": "What is 2 + 3?",
        "correct": "5",
        "distractors": ["4", "6"],
    }
    return Question(**{**values, **changes})


def _set(*questions: Question, title: str = "Check: Setup") -> QuestionSet:
    return QuestionSet(title=title, questions=questions or (_question(),))


def _read(data: bytes) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return (
            json.loads(archive.read("h5p.json")),
            json.loads(archive.read("content/content.json")),
            archive.namelist(),
        )


def test_the_file_holds_only_the_two_documents_and_no_library_folder() -> None:
    _, _, names = _read(write_question_set(_set()))
    assert names == ["h5p.json", "content/content.json"]


def test_versions_match_the_b7_pin_and_the_lab_check() -> None:
    meta, content, _ = _read(write_question_set(_set()))
    listed = json.loads(
        (ROOT / "contracts/examples/h5p-practice.v1/content-types.json").read_text(
            "utf-8"
        )
    )
    pinned = next(
        t for t in listed["content_types"] if t["machine_name"] == "H5P.QuestionSet"
    )
    deps = {
        d["machineName"]: f"{d['majorVersion']}.{d['minorVersion']}"
        for d in meta["preloadedDependencies"]
    }
    assert meta["mainLibrary"] == "H5P.QuestionSet"
    assert pinned["version"].startswith(deps["H5P.QuestionSet"] + ".")
    assert deps["H5P.MultiChoice"] == "1.16"
    assert content["questions"][0]["library"] == "H5P.MultiChoice 1.16"


def test_each_question_keeps_its_order_and_has_one_correct_answer() -> None:
    questions = [_question(text="First?"), _question(text="Second?")]
    _, content, _ = _read(write_question_set(_set(*questions)))
    assert [q["params"]["question"] for q in content["questions"]] == [
        "<p>First?</p>",
        "<p>Second?</p>",
    ]
    for item in content["questions"]:
        answers = item["params"]["answers"]
        assert [a["text"] for a in answers] == [
            "<div>5</div>",
            "<div>4</div>",
            "<div>6</div>",
        ]
        assert [a["correct"] for a in answers] == [True, False, False]


def test_model_text_is_written_as_text_never_html() -> None:
    bad = '<img src=x onerror=alert(1)> & "x"'
    question = _question(
        text=bad, correct=bad + "1", distractors=[bad + "2"], explanation=bad
    )
    data = write_question_set(_set(question, title=bad))
    meta, content, _ = _read(data)
    written = json.dumps([meta, content])
    assert "<img" not in written
    assert (
        "&lt;img src=x onerror=alert(1)&gt;"
        in content["questions"][0]["params"]["question"]
    )
    assert "<" not in meta["title"] and ">" not in meta["title"]


def test_the_explanation_is_shown_with_the_correct_answer_only() -> None:
    _, content, _ = _read(write_question_set(_set(_question(explanation="Add them."))))
    feedback = [
        a["tipsAndFeedback"]["chosenFeedback"]
        for a in content["questions"][0]["params"]["answers"]
    ]
    assert feedback == ["<div>Add them.</div>", "", ""]


def test_the_same_input_gives_the_same_bytes_and_distinct_ids() -> None:
    question_set = _set(_question(), _question())
    first = write_question_set(question_set)
    assert first == write_question_set(question_set)
    ids = [q["subContentId"] for q in _read(first)[1]["questions"]]
    assert len(set(ids)) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "  "},
        {"correct": ""},
        {"distractors": []},
        {"distractors": [" "]},
        {"distractors": ["5"]},
        {"distractors": ["4", "4"]},
    ],
)
def test_a_question_without_exactly_one_clear_answer_is_refused(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _question(**changes)


def test_a_set_needs_a_title_and_a_question() -> None:
    with pytest.raises(ValidationError):
        QuestionSet(title="Check", questions=())
    with pytest.raises(ValidationError):
        QuestionSet(title=" ", questions=(_question(),))


@pytest.mark.parametrize("title", ["<>", "<<>>", " < > ", "<  <>  >"])
def test_a_title_that_is_empty_without_angle_brackets_is_refused(title: str) -> None:
    with pytest.raises(ValidationError):
        QuestionSet(title=title, questions=(_question(),))
    with pytest.raises(ValidationError):
        _question(text=title)


def test_a_title_with_angle_brackets_is_written_without_them() -> None:
    data = write_question_set(
        _set(_question(text="<b> or <i>?"), title="< Check <b> >")
    )
    meta, content, _ = _read(data)
    assert meta["title"] == "Check b"
    assert content["questions"][0]["metadata"]["title"] == "b or i?"
    assert (
        content["questions"][0]["params"]["question"]
        == "<p>&lt;b&gt; or &lt;i&gt;?</p>"
    )

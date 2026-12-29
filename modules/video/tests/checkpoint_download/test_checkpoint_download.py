"""The download of approved checkpoint questions: one .h5p file per chapter and a course.yaml
fragment (FR-V-14, design 15.5 and 15.6). Pure code: no database, no model, no storage."""

import io
import json
import zipfile

import pytest
import yaml
from contracts.schema import load_schema
from h5p import Question
from jsonschema import Draft202012Validator

from video.checkpoints import download

FRAGMENT = "course-fragment.yaml"


def questions(count: int = 2) -> tuple[Question, ...]:
    return tuple(
        Question(
            text=f"Question {n}: what does a variable hold?",
            correct="A value",
            distractors=("A loop", "A file"),
            explanation="A variable names a value.",
        )
        for n in range(1, count + 1)
    )


def chapter(
    number: int = 1, *, title: str = "Variables", **overrides: object
) -> download.ApprovedQuestions:
    values: dict[str, object] = {
        "number": number,
        "title": title,
        "idnumber": f"cp-01-02-r1-{number:02d}",
        "questions": questions(),
    } | overrides
    return download.ApprovedQuestions(**values)  # type: ignore[arg-type]


def opened(data: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(data))


def activities(data: bytes) -> list[dict[str, object]]:
    text = opened(data).read(FRAGMENT).decode("utf-8")
    return yaml.safe_load(text)["activities"]  # type: ignore[no-any-return]


def activity_validator() -> Draft202012Validator:
    schema = load_schema()
    return Draft202012Validator(
        {
            "$schema": schema["$schema"],
            "$defs": schema["$defs"],
            "$ref": "#/$defs/activity",
        }
    )


# --- what the zip holds ---------------------------------------------------------------------


def test_the_zip_holds_one_h5p_file_per_chapter_and_the_fragment() -> None:
    data = download.build_download([chapter(1), chapter(2)])
    assert sorted(opened(data).namelist()) == [
        "checkpoints/cp-01-02-r1-01.h5p",
        "checkpoints/cp-01-02-r1-02.h5p",
        FRAGMENT,
    ]


def test_each_h5p_file_is_a_question_set_with_its_questions() -> None:
    data = download.build_download([chapter(1)])
    inner = opened(opened(data).read("checkpoints/cp-01-02-r1-01.h5p"))
    assert {"h5p.json", "content/content.json"} <= set(inner.namelist())
    assert json.loads(inner.read("h5p.json"))["mainLibrary"] == "H5P.QuestionSet"
    content = json.loads(inner.read("content/content.json"))
    assert len(content["questions"]) == 2


def test_the_activity_title_is_check_and_the_chapter_title() -> None:
    data = download.build_download([chapter(1, title="Loops and branches")])
    [entry] = activities(data)
    assert entry["title"] == "Check: Loops and branches"
    inner = opened(opened(data).read("checkpoints/cp-01-02-r1-01.h5p"))
    assert json.loads(inner.read("h5p.json"))["title"] == "Check: Loops and branches"


def test_nothing_in_the_zip_is_outside_the_checkpoints_folder_except_the_fragment() -> (
    None
):
    names = opened(download.build_download([chapter(1), chapter(2)])).namelist()
    for name in names:
        assert name == FRAGMENT or name.startswith("checkpoints/"), name
        assert not name.startswith("/") and ".." not in name and "\\" not in name


# --- the course.yaml fragment ---------------------------------------------------------------


def test_every_entry_is_an_ungraded_h5p_activity_that_names_its_file() -> None:
    data = download.build_download([chapter(1), chapter(2)])
    names = set(opened(data).namelist())
    for entry in activities(data):
        assert entry["type"] == "h5p"
        assert entry["graded"] is False
        assert entry["file"] in names


def test_every_entry_is_valid_against_the_b1_activity_schema() -> None:
    data = download.build_download([chapter(1), chapter(2), chapter(3)])
    errors = [
        error.message
        for entry in activities(data)
        for error in activity_validator().iter_errors(entry)
    ]
    assert errors == []


def test_the_entries_are_in_chapter_order_whatever_the_order_given() -> None:
    data = download.build_download([chapter(3), chapter(1), chapter(2)])
    assert [entry["idnumber"] for entry in activities(data)] == [
        "cp-01-02-r1-01",
        "cp-01-02-r1-02",
        "cp-01-02-r1-03",
    ]


def test_the_fragment_says_where_the_activities_go() -> None:
    text = opened(download.build_download([chapter(1)])).read(FRAGMENT).decode("utf-8")
    assert "directly after the Page that embeds the video" in text
    assert "chapter order" in text


def test_a_title_with_yaml_characters_comes_back_the_same() -> None:
    title = "Loops: for, while & #hashtags - 'quoted' \"double\" [list] {map}"
    [entry] = activities(download.build_download([chapter(1, title=title)]))
    assert entry["title"] == f"Check: {title}"


def test_no_url_and_no_full_path_is_written() -> None:
    text = opened(download.build_download([chapter(1)])).read(FRAGMENT).decode("utf-8")
    assert "://" not in text
    assert "/home" not in text and ":\\" not in text


# --- the questions are text, never markup ---------------------------------------------------


def test_model_text_with_markup_is_not_written_as_markup() -> None:
    risky = (
        Question(
            text="What does <script>alert(1)</script> do in HTML?",
            correct="<b>Runs</b> a script",
            distractors=("Nothing", "Draws"),
            explanation="<img src=x onerror=alert(1)>",
        ),
    )
    data = download.build_download([chapter(1, questions=risky)])
    inner = opened(opened(data).read("checkpoints/cp-01-02-r1-01.h5p"))
    content = inner.read("content/content.json").decode("utf-8")
    assert "<script>" not in content and "<img" not in content


# --- refusals --------------------------------------------------------------------------------


def test_nothing_approved_gives_no_download() -> None:
    with pytest.raises(download.DownloadError, match="approve"):
        download.build_download([])


def test_the_same_chapter_or_idnumber_twice_is_refused() -> None:
    with pytest.raises(download.DownloadError, match="twice"):
        download.build_download([chapter(1), chapter(1, idnumber="cp-01-02-r1-09")])
    with pytest.raises(download.DownloadError, match="twice"):
        download.build_download([chapter(1), chapter(2, idnumber="cp-01-02-r1-01")])


@pytest.mark.parametrize("idnumber", ["", "CP_01", "cp--01", "cp-01-", "a b"])
def test_an_idnumber_that_breaks_the_rule_is_refused(idnumber: str) -> None:
    with pytest.raises(download.DownloadError, match="idnumber"):
        download.build_download([chapter(1, idnumber=idnumber)])


@pytest.mark.parametrize("number", [0, -1, 100, True, 2.0, "1", None])
def test_a_supplied_chapter_number_must_be_a_whole_number_from_1_to_99(
    number: object,
) -> None:
    with pytest.raises(download.DownloadError, match="chapter number"):
        download.build_download(
            [
                download.ApprovedQuestions(
                    number=number,  # type: ignore[arg-type]
                    title="T",
                    idnumber="cp-01-02-r1-01",
                    questions=questions(),
                )
            ]
        )


@pytest.mark.parametrize(
    "name", ["cp-01-02-r1-01", "cp-01-02-r1-1", "cp-01-02-r1-021", "cp-01-02-r1"]
)
def test_chapter_2_with_an_idnumber_that_ends_in_another_chapter_is_refused(
    name: str,
) -> None:
    with pytest.raises(download.DownloadError, match="does not match"):
        download.build_download([chapter(2, idnumber=name)])


def test_an_idnumber_that_ends_in_its_own_chapter_is_accepted() -> None:
    assert download.build_download([chapter(2)])


def test_a_mismatch_builds_nothing_even_when_other_chapters_are_fine() -> None:
    with pytest.raises(download.DownloadError):
        download.build_download([chapter(1), chapter(2, idnumber="cp-01-02-r1-01")])


@pytest.mark.parametrize("title", ["", "   ", "<>", "<<>>", "\n\t"])
def test_a_chapter_without_a_usable_title_is_refused(title: str) -> None:
    with pytest.raises(download.DownloadError, match="title"):
        download.build_download([chapter(1, title=title)])


def test_a_chapter_without_questions_is_refused() -> None:
    with pytest.raises(download.DownloadError, match="questions"):
        download.build_download([chapter(1, questions=())])


def test_a_refusal_builds_nothing_and_never_holds_a_title() -> None:
    secret = "Alice Example's salary"
    with pytest.raises(download.DownloadError) as caught:
        download.build_download([chapter(1, title=secret), chapter(2, idnumber="X")])
    assert secret not in str(caught.value)
    assert "approve" in str(caught.value) or "idnumber" in str(caught.value)


def test_the_same_chapters_give_the_same_bytes() -> None:
    first = download.build_download([chapter(1), chapter(2)])
    second = download.build_download([chapter(2), chapter(1)])
    assert first == second


def test_the_input_is_not_changed() -> None:
    given = [chapter(2), chapter(1)]
    download.build_download(given)
    assert [c.number for c in given] == [2, 1]

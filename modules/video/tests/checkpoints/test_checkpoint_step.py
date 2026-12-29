"""FR-V-14 (part): drafting one chapter's questions, with the fake model only."""

from typing import Any

import model_interface as model
import pytest
from model_interface.providers import get_provider

from video.checkpoints import messages, step

WORDS = "PRIVATE-SPOKEN-WORDS"
SEGMENTS = [  # out of order, with a blank segment and speech outside the chapter
    {"start": 30.0, "end": 55.0, "text": "A commit records a snapshot."},
    {"start": 10.0, "end": 28.0, "text": f"Now git. {WORDS}"},
    {"start": 28.0, "end": 29.0, "text": "  "},
    {"start": 0.0, "end": 9.0, "text": "Earlier chapter."},
    {"start": 60.0, "end": 70.0, "text": "Next chapter."},
]


def item(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "question": "What does a commit record?",
        "correct_answer": "A snapshot",
        "distractors": ["A branch", "A remote"],
        "explanation": "The lecture says it records a snapshot.",
    }
    return {**values, **changes}


def inputs(count: int = 3) -> dict[str, Any]:
    return step.model_inputs(SEGMENTS, start=10.0, end=60.0, count=count, budget=4000)


def answer(data: dict[str, Any], *outputs: Any) -> Any:
    fake: Any = get_provider()
    fake.add_response(step.TASK, data, *outputs)
    return fake


def test_the_model_gets_only_this_chapters_speech_in_time_order() -> None:
    data = inputs(count=2)
    assert data["max_questions"] == 2
    assert [s["start"] for s in data["segments"]] == [10.0, 30.0]


def test_a_chapter_with_no_speech_stops_before_the_model() -> None:
    with pytest.raises(step.StepError, match="no speech"):
        step.model_inputs(SEGMENTS, start=200.0, end=300.0, count=3, budget=4000)


def test_a_long_chapter_is_condensed_to_the_budget() -> None:
    long = [
        {"start": float(i), "end": float(i) + 1, "text": "word " * 40}
        for i in range(600)
    ]
    data = step.model_inputs(long, start=0.0, end=600.0, count=3, budget=1000)
    assert len(data["segments"]) < len(long)


def test_good_output_becomes_questions() -> None:
    data = inputs()
    answer(data, {"questions": [item()]})
    [question] = step.draft_questions(data)
    assert question.text == "What does a commit record?"
    assert question.correct == "A snapshot"
    assert question.distractors == ("A branch", "A remote")
    assert question.explanation == "The lecture says it records a snapshot."


def test_no_more_than_the_asked_number_is_kept() -> None:
    data = inputs(count=1)
    answer(data, {"questions": [item(), item(question="Second?")]})
    assert [q.text for q in step.draft_questions(data)] == [
        "What does a commit record?"
    ]


@pytest.mark.parametrize(
    "bad",
    [
        {"correct_answer": "A branch"},
        {"question": "See www.example.org?"},
        {"explanation": "Read https://example.org"},
        {"question": "<>"},
    ],
)
def test_an_unusable_question_is_left_out(bad: dict[str, Any]) -> None:
    data = inputs()
    answer(data, {"questions": [item(**bad), item(question="Good one?")]})
    assert [q.text for q in step.draft_questions(data)] == ["Good one?"]


def test_no_usable_question_stops_without_showing_model_text() -> None:
    data = inputs()
    answer(data, {"questions": [item(question=f"{WORDS} www.example.org")]})
    with pytest.raises(step.StepError) as stopped:
        step.draft_questions(data)
    assert str(stopped.value) == messages.NO_USABLE_QUESTION


def test_output_that_breaks_the_schema_is_retried_once() -> None:
    data = inputs()
    fake = answer(
        data, {"questions": [item(distractors=["only one"])]}, {"questions": [item()]}
    )
    assert len(step.draft_questions(data)) == 1
    assert len(fake.requests) == 2


def test_output_that_stays_wrong_fails() -> None:
    data = inputs()
    answer(data, {"questions": []})
    with pytest.raises(model.ModelError):
        step.draft_questions(data)


def test_sql_and_html_in_a_question_stay_as_text() -> None:
    data = inputs()
    answer(data, {"questions": [item(question="What does <b> do, and a <> b?")]})
    assert step.draft_questions(data)[0].text == "What does <b> do, and a <> b?"


@pytest.mark.parametrize(("value", "count"), [("", 3), ("  ", 3), ("1", 1), ("10", 10)])
def test_the_question_count_setting(value: str, count: int) -> None:
    assert step.question_count({"VIDEO_CHECKPOINT_QUESTIONS": value}) == count


@pytest.mark.parametrize("value", ["0", "11", "-1", "two", "2.5"])
def test_a_bad_question_count_is_refused(value: str) -> None:
    with pytest.raises(step.StepError, match="VIDEO_CHECKPOINT_QUESTIONS"):
        step.question_count({"VIDEO_CHECKPOINT_QUESTIONS": value})


def test_the_input_budget_setting_has_its_own_name_and_default() -> None:
    assert step.input_budget({}) == 4000
    assert step.input_budget({"VIDEO_CHECKPOINT_INPUT_BUDGET": "900"}) == 900
    with pytest.raises(step.StepError, match="VIDEO_CHECKPOINT_INPUT_BUDGET"):
        step.input_budget({"VIDEO_CHECKPOINT_INPUT_BUDGET": "lots"})


@pytest.mark.parametrize(
    "link",
    [
        "See example.com",
        "See docs.python.org/3 first",
        "Visit Example.NET.",
        "Read [reference](example.com)",
        "Read [the notes](notes.html)",
        "See www.example.in",
        "See https://example.org",
    ],
)
def test_every_form_of_link_is_left_out(link: str) -> None:
    data = inputs()
    answer(data, {"questions": [item(explanation=link), item(question="Good one?")]})
    assert [q.text for q in step.draft_questions(data)] == ["Good one?"]


@pytest.mark.parametrize(
    "code",
    [
        "What does System.out.println do?",
        "What is in main.py and index.html?",
        "What does console.log print?",
        "What is items[0](x) in this code?",
        "What does <a href> do?",
    ],
)
def test_code_a_lecture_teaches_is_not_taken_for_a_link(code: str) -> None:
    data = inputs()
    answer(data, {"questions": [item(question=code)]})
    assert step.draft_questions(data)[0].text == code

"""FR-V-14 (part): the checks on questions a mentor edited, before they are saved (design 15.5)."""

from typing import Any

import pytest

from video.checkpoints import questions


def good(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "question": "What does a commit record?",
        "correct_answer": "A snapshot",
        "distractors": ["A branch", "A remote"],
        "explanation": "The lecture says so.",
    }
    return {**values, **changes}


def test_good_questions_come_back_trimmed_and_in_order() -> None:
    first = good(question="  Why?  ", distractors=[" A ", "B "])
    cleaned = questions.clean([first, good(question="Second?")])
    assert [q["question"] for q in cleaned] == ["Why?", "Second?"]
    assert cleaned[0]["distractors"] == ["A", "B"]


def test_an_empty_list_is_allowed_and_means_every_question_was_dropped() -> None:
    assert questions.clean([]) == []


def test_the_explanation_may_be_empty() -> None:
    assert questions.clean([good(explanation="  ")])[0]["explanation"] == ""


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "text",
        {"question": "x"},
        [None],
        ["text"],
        [good(question="")],
        [good(question="   ")],
        [good(correct_answer="")],
        [good(distractors=[])],
        [good(distractors=["only one"])],
        [good(distractors=["a", "b", "c", "d"])],
        [good(distractors=["a", ""])],
        [good(distractors="a")],
        [good(distractors=[1, 2])],
        [good(question=5)],
        [good(question="q" * 301)],
        [good(correct_answer="a" * 201)],
        [good(distractors=["d" * 201, "e"])],
        [good(explanation="e" * 601)],
        [good(correct_answer="Same", distractors=["Same", "Other"])],
        [good(distractors=["Dup", "Dup"])],
        [{**good(), "extra": "field"}],
        [{k: v for k, v in good().items() if k != "explanation"}],
        [good()] * 11,
    ],
)
def test_a_question_that_cannot_be_used_is_refused_with_a_message(bad: Any) -> None:
    with pytest.raises(questions.QuestionError) as caught:
        questions.clean(bad)
    assert "question" in str(caught.value).lower()


@pytest.mark.parametrize(
    "text",
    [
        "See https://example.invalid/page",
        "Go to www.example.invalid",
        "Visit example.com now",
        "Read [this](https://x.invalid)",
    ],
)
def test_a_link_in_any_field_is_refused(text: str) -> None:
    for field in ("question", "correct_answer", "explanation"):
        with pytest.raises(questions.QuestionError):
            questions.clean([good(**{field: text})])
    with pytest.raises(questions.QuestionError):
        questions.clean([good(distractors=[text, "B"])])


def test_markup_is_kept_as_text_because_every_place_that_shows_it_escapes_it() -> None:
    cleaned = questions.clean([good(question="What does <b>x</b> do?")])
    assert cleaned[0]["question"] == "What does <b>x</b> do?"


def test_the_message_never_holds_the_text_that_was_refused() -> None:
    words = "PRIVATE-SPOKEN-WORDS"
    with pytest.raises(questions.QuestionError) as caught:
        questions.clean([good(question=f"{words} https://x.invalid")])
    assert words not in str(caught.value)


def test_the_input_is_not_changed() -> None:
    given = [good(question="  Why?  ")]
    questions.clean(given)
    assert given[0]["question"] == "  Why?  "

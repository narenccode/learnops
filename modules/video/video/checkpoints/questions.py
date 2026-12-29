"""Check the questions a mentor edited before they are saved (FR-V-14, design 15.5).

The same limits as the model's answer schema (`step.OUTPUT_SCHEMA`), the same link rule as drafting,
and the `h5p.Question` rule that answers differ, so a saved question can always be written into an
`.h5p` file. Markup is kept as text: every place that shows or writes it escapes it (design 15.7).
Messages name a question by its number and never quote it.
"""

from __future__ import annotations

from typing import Any, Final

from h5p import Question
from pydantic import ValidationError

from video.checkpoints import review_messages as messages
from video.checkpoints import step

FIELDS: Final = ("question", "correct_answer", "distractors", "explanation")
LIMITS: Final = {
    "question": 300,
    "correct_answer": 200,
    "distractor": 200,
    "explanation": 600,
}


class QuestionError(Exception):
    """The questions cannot be saved; the message says which one and what to do."""


def _refuse(number: int, reason: str) -> QuestionError:
    return QuestionError(messages.QUESTION_REFUSED.format(number=number, reason=reason))


def _text(
    number: int, field: str, value: object, limit: int, *, may_be_empty: bool
) -> str:
    if not isinstance(value, str):
        raise _refuse(number, messages.NOT_AN_OBJECT)
    cleaned = value.strip()
    if not cleaned and not may_be_empty:
        raise _refuse(number, messages.EMPTY_TEXT.format(field=field))
    if len(cleaned) > limit:
        raise _refuse(number, messages.TOO_LONG.format(field=field, most=limit))
    if step.LINK.search(cleaned):
        raise _refuse(number, messages.LINK)
    return cleaned


def _one(number: int, item: object) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise _refuse(number, messages.NOT_AN_OBJECT)
    if set(item) != set(FIELDS):
        raise _refuse(number, messages.MISSING_FIELD)
    question = _text(
        number, "question", item["question"], LIMITS["question"], may_be_empty=False
    )
    correct = _text(
        number,
        "correct answer",
        item["correct_answer"],
        LIMITS["correct_answer"],
        may_be_empty=False,
    )
    wrong = item["distractors"]
    if not isinstance(wrong, list) or not 2 <= len(wrong) <= 3:
        raise _refuse(number, messages.WRONG_COUNT)
    distractors = [
        _text(number, "wrong answer", w, LIMITS["distractor"], may_be_empty=False)
        for w in wrong
    ]
    explanation = _text(
        number,
        "explanation",
        item["explanation"],
        LIMITS["explanation"],
        may_be_empty=True,
    )
    try:
        Question(
            text=question,
            correct=correct,
            distractors=tuple(distractors),
            explanation=explanation,
        )
    except ValidationError:
        raise _refuse(number, messages.SAME_ANSWERS) from None
    return {
        "question": question,
        "correct_answer": correct,
        "distractors": distractors,
        "explanation": explanation,
    }


def clean(raw: object) -> list[dict[str, Any]]:
    """The questions, trimmed. An empty list is allowed: it means every question was dropped."""
    if not isinstance(raw, list):
        raise QuestionError(messages.NOT_A_LIST)
    if len(raw) > step.MAX_COUNT:
        raise QuestionError(messages.TOO_MANY.format(most=step.MAX_COUNT))
    return [_one(number, item) for number, item in enumerate(raw, start=1)]

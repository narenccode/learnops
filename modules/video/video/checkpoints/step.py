"""Draft the questions of one chapter (FR-V-14, design 15.3). Nothing is stored or published here.

The answers come back as drafts: a mentor approves them before anything reaches learners (C-09).
model.run() retries once when the answer breaks the schema (PRD B5.2).
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import Any, Final

import model_interface as model
from h5p import Question
from pydantic import ValidationError

from video.chapters import step as chapters
from video.checkpoints import messages

TASK: Final = "video_checkpoints"
COUNT_VARIABLE: Final = "VIDEO_CHECKPOINT_QUESTIONS"
DEFAULT_COUNT: Final = 3  # provisional until the G-9 lab run (design A5)
MAX_COUNT: Final = 10
INPUT_TOKENS_VARIABLE: Final = "VIDEO_CHECKPOINT_INPUT_BUDGET"
DEFAULT_INPUT_TOKENS: Final = 4000  # as for chapters
# Links are never wanted: web addresses, bare names ending .com, .org, .net or .edu, and Markdown
# links. Other endings are not matched, as they would catch code such as main.py, and a "[" right
# after a word is indexing, not a link. Tags are not refused: a lecture may teach HTML or SQL, and
# every place that shows this text escapes it.
LINK: Final = re.compile(
    r"://|\bwww\.|\b[a-z0-9-]+\.(?:com|org|net|edu)\b|(?<!\w)\[[^\]]+\]\([^)]+\)",
    re.IGNORECASE,
)


def _text(longest: int) -> dict[str, Any]:
    return {"type": "string", "pattern": "\\S", "maxLength": longest}


INPUT_SCHEMA: Final = {
    "type": "object",
    "required": ["segments", "max_questions"],
    "additionalProperties": False,
    "properties": {
        "segments": chapters.INPUT_SCHEMA["properties"]["segments"],  # type: ignore[index]
        "max_questions": {"type": "integer", "minimum": 1, "maximum": MAX_COUNT},
    },
}
OUTPUT_SCHEMA: Final = {
    "type": "object",
    "required": ["questions"],
    "additionalProperties": False,
    "properties": {
        "questions": {
            "type": "array",
            "minItems": 1,
            "maxItems": MAX_COUNT,
            "items": {
                "type": "object",
                "required": [
                    "question",
                    "correct_answer",
                    "distractors",
                    "explanation",
                ],
                "additionalProperties": False,
                "properties": {
                    "question": _text(300),
                    "correct_answer": _text(200),
                    "distractors": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 3,
                        "items": _text(200),
                    },
                    "explanation": _text(600),
                },
            },
        }
    },
}


class StepError(Exception):
    """The step stopped; the message says why and what to do, and holds no transcript text."""


def task_spec() -> model.TaskSpec:
    """Registered on first use, so a second import cannot register it twice."""
    try:
        return model.get_task(TASK)
    except model.UnregisteredTask:
        return model.register_task(TASK, INPUT_SCHEMA, OUTPUT_SCHEMA)


def question_count(env: Mapping[str, str] | None = None) -> int:
    """Questions per chapter (VIDEO_CHECKPOINT_QUESTIONS). Empty or unset means the default."""
    raw = (os.environ if env is None else env).get(COUNT_VARIABLE, "").strip()
    if not raw:
        return DEFAULT_COUNT
    if not (raw.isascii() and raw.isdigit()) or not 1 <= int(raw) <= MAX_COUNT:
        raise StepError(
            messages.BAD_QUESTION_COUNT.format(
                variable=COUNT_VARIABLE, most=MAX_COUNT, default=DEFAULT_COUNT
            )
        )
    return int(raw)


def input_budget(env: Mapping[str, str] | None = None) -> int:
    """The most estimated tokens of transcript one call may carry."""
    try:
        return chapters.input_budget(env, INPUT_TOKENS_VARIABLE, DEFAULT_INPUT_TOKENS)
    except chapters.StepError as error:
        raise StepError(str(error)) from None


def model_inputs(
    segments: list[dict[str, Any]], *, start: float, end: float, count: int, budget: int
) -> dict[str, Any]:
    """The speech that starts inside [start, end), in time order, condensed to fit the budget."""
    spoken = [
        {"start": s["start"], "end": s["end"], "text": s["text"]}
        for s in sorted(segments, key=lambda s: (s["start"], s["end"]))
        if start <= s["start"] < end and s["text"].strip()
    ]
    if not spoken:
        raise StepError(messages.NO_SPEECH)
    return {
        "segments": chapters.condense(spoken, 0.0, budget),
        "max_questions": count,
    }


def _question(item: Mapping[str, Any]) -> Question | None:
    """None for a question that cannot be shown: repeated answers or a link."""
    texts = [
        item["question"],
        item["correct_answer"],
        item["explanation"],
        *item["distractors"],
    ]
    if any(LINK.search(text) for text in texts):
        return None
    try:
        return Question(
            text=item["question"],
            correct=item["correct_answer"],
            distractors=tuple(item["distractors"]),
            explanation=item["explanation"].strip(),
        )
    except ValidationError:
        return None


def draft_questions(inputs: dict[str, Any]) -> list[Question]:
    spec = task_spec()
    result = model.run(TASK, inputs, spec.output_schema)
    usable = [q for item in result.data["questions"] if (q := _question(item))]
    if not usable:
        raise StepError(messages.NO_USABLE_QUESTION)
    return usable[: inputs["max_questions"]]

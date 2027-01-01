"""The three model tasks of the practice step (FR-S-12, design 15.3), registered through B5.

One task per kind, so a prompt and a schema can change without touching the others. Their prompts are
`libs/model_interface/prompts/studio_practice_<kind>/v1.md`, next to Video's. The answers are drafts:
a mentor approves each item before anything reaches learners (C-09, root rule 5). Nothing here calls a
model; the caller runs `model.run(...)` with the spec's output schema (as Video's checkpoints do).
"""

from __future__ import annotations

from typing import Any, Final

import model_interface as model

from studio import messages

TASKS: Final = {
    "question_set": "studio_practice_question_set",
    "drag_and_drop": "studio_practice_drag_and_drop",
    "branching": "studio_practice_branching",
}
MAX_ITEMS: Final = 10
MIN_NODES: Final = (
    3  # a scenario needs a start and two ways on, so fewer cannot be asked for
)
MAX_NODES: Final = 12
# Links are never wanted in a draft, and a schema cannot count on the writer to leave them out, so the
# text fields refuse "://" and "www." and must hold a visible character. Markup is not refused: a week
# may teach HTML, and every place that shows or writes this text escapes it (design 15.7).
TEXT_PATTERN: Final = r"^(?![\s\S]*(?:://|[Ww]{3}\.))[\s\S]*\S"
ID_PATTERN: Final = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class PracticeError(Exception):
    """A draft or a kind cannot be used; the message says what to do and holds no model text."""


class PracticeNotFound(PracticeError):
    """There is no such draft or item (an answer of 404 on the web)."""


class PracticeConflict(PracticeError):
    """The draft is in a state this step cannot work from (an answer of 409 on the web)."""


def _text(longest: int) -> dict[str, Any]:
    return {"type": "string", "pattern": TEXT_PATTERN, "maxLength": longest}


def _id() -> dict[str, Any]:
    return {"type": "string", "pattern": ID_PATTERN, "maxLength": 40}


def _list(item: dict[str, Any], low: int, high: int) -> dict[str, Any]:
    return {"type": "array", "minItems": low, "maxItems": high, "items": item}


def _object(required: list[str], properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "required": required,
        "additionalProperties": False,
        "properties": properties,
    }


def _input_schema(fewest: int) -> dict[str, Any]:
    """The request. `max_items` is the most questions, exercises or scenes the draft may hold; the
    caller refuses a longer answer (`checks.check`), because a schema cannot know the request."""
    return _object(
        ["week_title", "week_text", "max_items"],
        {
            "week_title": {"type": "string", "minLength": 1, "maxLength": 200},
            "week_text": {"type": "string", "minLength": 1, "maxLength": 30000},
            "max_items": {"type": "integer", "minimum": fewest, "maximum": MAX_ITEMS},
        },
    )


INPUT_SCHEMAS: Final = {
    "question_set": _input_schema(1),
    "drag_and_drop": _input_schema(1),
    "branching": _input_schema(MIN_NODES),
}

_QUESTION: Final = _object(
    ["question", "correct_answer", "distractors", "explanation"],
    {
        "question": _text(300),
        "correct_answer": _text(200),
        "distractors": _list(_text(200), 2, 3),
        "explanation": _text(600),
    },
)
_MATCHING: Final = _object(
    ["kind", "instruction", "pairs"],
    {
        "kind": {"const": "matching"},
        "instruction": _text(300),
        "pairs": _list(
            _object(["item", "target"], {"item": _text(120), "target": _text(120)}),
            2,
            8,
        ),
    },
)
_ORDERING: Final = _object(
    ["kind", "instruction", "steps"],
    {
        "kind": {"const": "ordering"},
        "instruction": _text(300),
        "steps": _list(_text(160), 3, 8),
    },
)
_NODE: Final = _object(
    ["id", "text", "ending", "choices"],
    {
        "id": _id(),
        "text": _text(600),
        "feedback": _text(300),
        "ending": {"type": "boolean"},
        "choices": _list(
            _object(["label", "goes_to"], {"label": _text(160), "goes_to": _id()}),
            0,
            4,
        ),
    },
)

OUTPUT_SCHEMAS: Final = {
    "question_set": _object(
        ["questions"], {"questions": _list(_QUESTION, 1, MAX_ITEMS)}
    ),
    "drag_and_drop": _object(
        ["exercises"],
        {"exercises": _list({"oneOf": [_MATCHING, _ORDERING]}, 1, MAX_ITEMS)},
    ),
    "branching": _object(
        ["title", "start", "nodes"],
        {
            "title": _text(120),
            "start": _id(),
            "nodes": _list(_NODE, MIN_NODES, MAX_NODES),
        },
    ),
}


def task_spec(kind: str) -> model.TaskSpec:
    """The task of one kind, registered on first use so a second import cannot register it twice."""
    if kind not in TASKS:
        raise PracticeError(
            messages.PRACTICE_UNKNOWN_KIND.format(kind=kind, kinds=", ".join(TASKS))
        )
    name = TASKS[kind]
    try:
        return model.get_task(name)
    except model.UnregisteredTask:
        return model.register_task(name, INPUT_SCHEMAS[kind], OUTPUT_SCHEMAS[kind])

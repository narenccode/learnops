"""The review card of one draft: a model answer split into items a mentor keeps or drops (design 15.4).

B7 defines no structure for a card, so this is Studio's own private format, held in the database. A card
is a list of items: `{"id": "i1", "state": "pending" | "kept" | "dropped", "content": {...}}`. The content
is one question, one exercise, or (for a branching scenario) the whole scenario, which is kept or dropped
as one. Nothing here touches a database or calls a model; every function returns a new card and leaves
the one it was given alone. A refusal names an item by its id and never repeats the model's text.
"""

from __future__ import annotations

import copy
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, best_match

from studio import messages
from studio.practice import checks
from studio.practice.tasks import (
    OUTPUT_SCHEMAS,
    TASKS,
    PracticeError,
    PracticeNotFound,
)

ITEM_STATES = ("pending", "kept", "dropped")
# The part of an answer that holds the items, and whether each of them is its own item.
_LIST = {"question_set": "questions", "drag_and_drop": "exercises"}


def card_from_output(
    kind: str, output: dict[str, Any], max_items: int
) -> list[dict[str, Any]]:
    """The card for a model answer, or `PracticeError` when the answer cannot be shown to a mentor.

    The schema is checked first, then the count and the repeated answers (`checks.check`)."""
    if kind not in TASKS:
        raise PracticeError(
            messages.PRACTICE_UNKNOWN_KIND.format(kind=kind, kinds=", ".join(TASKS))
        )
    if not Draft202012Validator(OUTPUT_SCHEMAS[kind]).is_valid(output):
        raise PracticeError(messages.PRACTICE_NOT_VALID.format(kind=kind))
    checks.check(kind, output, max_items)
    contents = output[_LIST[kind]] if kind in _LIST else [output]
    return [
        {"id": f"i{number}", "state": "pending", "content": copy.deepcopy(content)}
        for number, content in enumerate(contents, start=1)
    ]


def mark(items: list[dict[str, Any]], item_id: str, state: str) -> list[dict[str, Any]]:
    """The card with one item kept, dropped, or put back to pending. A mentor may change their mind."""
    if state not in ITEM_STATES:
        raise PracticeError(
            messages.PRACTICE_BAD_ITEM_STATE.format(
                state=state, states=", ".join(ITEM_STATES)
            )
        )
    if item_id not in {item["id"] for item in items}:
        raise PracticeNotFound(messages.PRACTICE_NO_ITEM.format(item=item_id))
    return [
        {**item, "state": state} if item["id"] == item_id else dict(item)
        for item in items
    ]


def _answer_of(kind: str, contents: list[Any]) -> dict[str, Any]:
    """The model-answer shape of a card's items, so an edit is checked by the checks a draft passes."""
    if kind in _LIST:
        return {_LIST[kind]: contents}
    whole: dict[str, Any] = contents[0]  # a scenario is one item, kept or dropped whole
    return whole


def _where(error: ValidationError) -> str:
    """Which part of the answer an error is about, by field names and item numbers only. The error's own
    text holds the value it refused, so it is never passed on; a path can hold only names the schema knows
    (an unknown field is refused at its parent)."""
    named: list[str] = []
    for part in error.absolute_path:
        if not isinstance(part, int):
            named.append(str(part))
        elif named:
            named[-1] = f"{named[-1]} {part + 1}"
        else:
            named.append(f"item {part + 1}")
    if error.validator == "required" and isinstance(error.validator_value, list):
        given = error.instance if isinstance(error.instance, dict) else {}
        named.extend(str(name) for name in error.validator_value if name not in given)
    return " > ".join(named) or "the whole item"


def edit(
    kind: str,
    items: list[dict[str, Any]],
    item_id: str,
    content: Any,
    max_items: int,
) -> list[dict[str, Any]]:
    """The card with one item replaced by `content`, which puts it back to pending (a mentor must look at
    what she wrote again, and the other items keep their choice).

    The whole answer is rebuilt and checked as a model answer is (schema, then `checks.check`), so an edit
    can never store what a draft could not. A refusal names the part that does not fit by its field name,
    never by its text."""
    if kind not in TASKS:
        raise PracticeError(
            messages.PRACTICE_UNKNOWN_KIND.format(kind=kind, kinds=", ".join(TASKS))
        )
    if item_id not in {item["id"] for item in items}:
        raise PracticeNotFound(messages.PRACTICE_NO_ITEM.format(item=item_id))
    replaced = [
        {"id": item_id, "state": "pending", "content": copy.deepcopy(content)}
        if item["id"] == item_id
        else dict(item)
        for item in items
    ]
    output = _answer_of(kind, [item["content"] for item in replaced])
    error = best_match(Draft202012Validator(OUTPUT_SCHEMAS[kind]).iter_errors(output))
    if error is not None:
        raise PracticeError(
            messages.PRACTICE_EDIT_NOT_VALID.format(kind=kind, where=_where(error))
        )
    checks.check(kind, output, max_items)
    return replaced


def set_state(items: list[dict[str, Any]]) -> str:
    """`kept` when at least one item is kept, `dropped` when every item is, otherwise `ready`."""
    states = {item["state"] for item in items}
    if "kept" in states:
        return "kept"
    if states == {"dropped"}:
        return "dropped"
    return "ready"


def kept_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The items a build would pack into the course."""
    return [item for item in items if item["state"] == "kept"]

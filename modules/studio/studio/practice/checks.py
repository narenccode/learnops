"""Checks on a model answer that its schema cannot make (FR-S-12, design 15.3 and 15.5).

The schema fixes the shape and the lengths; these functions catch repeated answers and a branching
scenario that cannot be played. An item is named by its number, never by its text, so a refusal
cannot repeat what a learner or the model wrote (design 15.7). Nothing here touches a database.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from studio import messages
from studio.practice.tasks import PracticeError, TASKS


def _same(text: str) -> str:
    """A text compared without case and without extra spaces, so "A  Branch" equals "a branch"."""
    return " ".join(text.split()).casefold()


def _all_different(texts: list[str]) -> bool:
    seen = {_same(text) for text in texts}
    return len(seen) == len(texts)


def _question_set(output: dict[str, Any]) -> None:
    for number, item in enumerate(output["questions"], start=1):
        answers = [item["correct_answer"], *item["distractors"]]
        if not _all_different(answers):
            raise PracticeError(
                messages.PRACTICE_QUESTION_REPEATS.format(number=number)
            )


def _drag_and_drop(output: dict[str, Any]) -> None:
    for number, exercise in enumerate(output["exercises"], start=1):
        if exercise["kind"] == "matching":
            groups = [
                [pair["item"] for pair in exercise["pairs"]],
                [pair["target"] for pair in exercise["pairs"]],
            ]
        else:
            groups = [exercise["steps"]]
        if not all(_all_different(group) for group in groups):
            raise PracticeError(
                messages.PRACTICE_EXERCISE_REPEATS.format(number=number)
            )


def _reachable(nodes: list[dict[str, Any]], start: str) -> set[str]:
    choices = {node["id"]: [c["goes_to"] for c in node["choices"]] for node in nodes}
    seen: set[str] = set()
    waiting = [start]
    while waiting:
        here = waiting.pop()
        if here in seen:
            continue
        seen.add(here)
        waiting.extend(choices[here])
    return seen


def _branching(output: dict[str, Any]) -> None:
    nodes = output["nodes"]
    ids: set[str] = set()
    for number, node in enumerate(nodes, start=1):
        if node["id"] in ids:
            raise PracticeError(messages.PRACTICE_NODE_SAME_ID.format(number=number))
        ids.add(node["id"])
    if output["start"] not in ids:
        raise PracticeError(messages.PRACTICE_START_MISSING)
    for number, node in enumerate(nodes, start=1):
        if node["ending"] and node["choices"]:
            raise PracticeError(
                messages.PRACTICE_ENDING_HAS_CHOICES.format(number=number)
            )
        if not node["ending"] and len(node["choices"]) < 2:
            raise PracticeError(messages.PRACTICE_TOO_FEW_CHOICES.format(number=number))
        if any(choice["goes_to"] not in ids for choice in node["choices"]):
            raise PracticeError(
                messages.PRACTICE_CHOICE_TARGET_MISSING.format(number=number)
            )
    reached = _reachable(nodes, output["start"])
    if not any(node["ending"] and node["id"] in reached for node in nodes):
        raise PracticeError(messages.PRACTICE_NO_ENDING)
    for number, node in enumerate(nodes, start=1):
        if node["id"] not in reached:
            raise PracticeError(
                messages.PRACTICE_NODE_UNREACHABLE.format(number=number)
            )


# What `max_items` counts for each kind: the questions, the exercises, the scenes (nodes).
_COUNTED = {
    "question_set": "questions",
    "drag_and_drop": "exercises",
    "branching": "nodes",
}

_CHECKS: dict[str, Callable[[dict[str, Any]], None]] = {
    "question_set": _question_set,
    "drag_and_drop": _drag_and_drop,
    "branching": _branching,
}


def check(kind: str, output: dict[str, Any], max_items: int) -> None:
    """Raise PracticeError when the answer of this kind cannot be shown to a mentor as it is.

    `max_items` is the number the request asked for at most. The output schema can only hold the
    largest number any request may ask for, so a longer answer than this one is refused here, first,
    before its items are read."""
    if kind not in _CHECKS:
        raise PracticeError(
            messages.PRACTICE_UNKNOWN_KIND.format(kind=kind, kinds=", ".join(TASKS))
        )
    count = len(output[_COUNTED[kind]])
    if count > max_items:
        raise PracticeError(
            messages.PRACTICE_TOO_MANY.format(
                count=count, things=messages.PRACTICE_THINGS[kind], limit=max_items
            )
        )
    _CHECKS[kind](output)

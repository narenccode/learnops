"""The completion conditions in availability rules, resolved to the activities they wait for
(CK-04, CK-05, CK-13; decision 0003 decision 5)."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from contracts.availability import (
    PREVIOUS_ACTIVITY,
    conditions_of_type,
    resolve_previous_cmid,
)

from .items import Entry, entries

Node = tuple[
    int, int
]  # section position, activity position (SECTION for the section itself)
SECTION = -1
# Moodle's `e` values (decision 0022): 1 complete, 2 passed, 3 failed. 0 waits for "not complete".
PREVIOUS = PREVIOUS_ACTIVITY


@dataclass(frozen=True)
class Wait:
    condition: object  # the condition as it stands in the model
    holder: Node
    cm: object  # as written
    target: Node | None  # None: no activity of the model
    expected: object  # Moodle's `e`
    required: bool  # only "and" groups above it, so the holder cannot open without it


def nodes(model: Mapping[str, Any]) -> dict[Node, Entry]:
    """Every section and activity by position, in course order."""
    positions = [
        (s, a)
        for s, section in enumerate(model["sections"])
        for a in (SECTION, *range(len(section["activities"])))
    ]
    return dict(zip(positions, entries(model), strict=True))


def waits(model: Mapping[str, Any]) -> list[Wait]:
    course = nodes(model)
    by_cmid: dict[int, Node] = {}
    for node, entry in course.items():
        if node[1] != SECTION:
            by_cmid.setdefault(entry.data["cmid"], node)
    found: list[Wait] = []
    for node, entry in course.items():
        availability = entry.data["availability"]
        required = {id(condition) for condition in _required(availability)}
        for condition in conditions_of_type(availability, "completion"):
            cm = condition.get("cm")
            wanted = cm
            if cm == PREVIOUS_ACTIVITY:
                position = None if node[1] == SECTION else node[1]
                wanted = resolve_previous_cmid(dict(model), node[0], position)
            target = by_cmid.get(wanted) if type(wanted) is int else None
            found.append(
                Wait(
                    condition,
                    node,
                    cm,
                    target,
                    condition.get("e"),
                    id(condition) in required,
                )
            )
    return found


def _required(node: object) -> Iterator[object]:
    if not isinstance(node, dict):
        return
    if node.get("type") == "completion":
        yield node
    children = node.get("c")
    if node.get("op") == "&" and isinstance(children, list):
        for child in children:
            yield from _required(child)

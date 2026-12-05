"""CK-09: no valid marking table, or its points differ from the assignment's (checker design
§3.4; PRD B1.3)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry, activities
from .numbers import exact, shown
from .result import Result, State

RULE = "CK-09"


def ck09(model: Mapping[str, Any]) -> list[Result]:
    return [_judge(entry) for entry in activities(model, "assignment")]


def _judge(entry: Entry) -> Result:
    grade = entry.data["grade_item"]
    table = entry.data.get("marking_table")
    if grade is None:
        # Open question for the guide: FR-C-03 says "assignment", the proposal is graded only.
        return _not_checked(entry, messages.CK09_UNGRADED, "ungraded_assignment")
    if table is None:
        return _not_checked(entry, messages.CK09_UNKNOWN, "null_value")
    if not table["present"]:
        return _finding(entry, messages.CK09_NO_TABLE.format(name=entry.name))
    if table.get("points_total") is None:
        return _finding(entry, messages.CK09_NO_TOTAL.format(name=entry.name))
    total, points = exact(table["points_total"]), exact(grade["max_grade"])
    if total is None or points is None:
        return _not_checked(entry, messages.CK09_INEXACT, "null_value")
    if total == points:
        return Result(RULE, State.PASS, entry.item)
    text = messages.CK09_MISMATCH.format(
        name=entry.name, table=shown(total), points=shown(points)
    )
    return _finding(entry, text)


def _finding(entry: Entry, text: str) -> Result:
    return Result(RULE, State.FINDING, entry.item, text, messages.CK09_FIX)


def _not_checked(entry: Entry, text: str, code: str) -> Result:
    return Result(
        RULE,
        State.NOT_CHECKED,
        entry.item,
        text.format(name=entry.name),
        reason_code=code,
    )

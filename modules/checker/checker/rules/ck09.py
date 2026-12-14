"""CK-09: no valid marking table, or its points differ from the assignment's (checker design
§3.4; PRD B1.3).

A protected item is `not checked` (guide, issue #112, 7 December 2026).

A Scale assignment has no points to compare, but `grade_item` holds `max_grade` only, so this rule
cannot yet tell one from a points assignment. The guide approved an optional B2 `grade_item.type`
on 7 December 2026; once it exists, a Scale assignment is `not checked`."""

from collections.abc import Collection, Mapping
from typing import Any

from .. import messages
from .items import PROTECTED, Entry, activities
from .numbers import exact, shown
from .result import Result, State

RULE = "CK-09"


def ck09(
    model: Mapping[str, Any], protected_idnumbers: Collection[str] = ()
) -> list[Result]:
    protected = {*PROTECTED, *protected_idnumbers}
    return [_judge(entry, protected) for entry in activities(model, "assignment")]


def _judge(entry: Entry, protected: Collection[str]) -> Result:
    grade = entry.data["grade_item"]
    table = entry.data.get("marking_table")
    if entry.item.idnumber in protected:
        return _not_checked(entry, messages.CK09_PROTECTED, "protected_item")
    if grade is None:
        # The guide (issue #112, 5 December 2026): graded assignments only. B1.3 still says every
        # assignment has a table, so this stays `not checked` until that contract change merges.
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

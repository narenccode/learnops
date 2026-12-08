"""CK-03: graded points differ from the target total (checker design §3.2, §3.4)."""

from collections.abc import Mapping
from decimal import Decimal, Inexact, localcontext
from typing import Any

from .. import messages
from .items import Entry, entries
from .numbers import exact, shown
from .result import Result, State

RULE = "CK-03"
PACKAGE_TARGET = Decimal(100)  # B1 default, for a package that declares none
PRECISION = 100  # a sum that does not fit is not rounded: it is not checked


def ck03(model: Mapping[str, Any]) -> list[Result]:
    """One result for the whole course. The target is never taken from the grade items."""
    declared = model["course"].get("total_points")
    if declared is None:
        if model["source"]["kind"] != "package":
            return [_not_checked(messages.CK03_NO_TARGET)]
        declared = PACKAGE_TARGET
    graded = [e for e in entries(model) if e.kind and e.data["grade_item"] is not None]
    total = _sum(graded)
    target = exact(declared)
    if total is None or target is None:
        return [_not_checked(messages.CK03_INEXACT)]
    if total == target:
        return [Result(RULE, State.PASS, None)]
    counted = ", ".join(
        messages.CK03_ITEM.format(name=e.name, points=_points(e)) for e in graded
    )
    return [
        Result(
            RULE,
            State.FINDING,
            None,
            messages.CK03_FINDING.format(
                sum=shown(total),
                target=shown(target),
                difference=shown(abs(total - target)),
            ),
            messages.CK03_FIX.format(items=counted or messages.CK03_NO_ITEMS),
        )
    ]


def _sum(graded: list[Entry]) -> Decimal | None:
    with localcontext() as context:
        context.prec = PRECISION
        context.traps[Inexact] = True
        total = Decimal(0)
        for entry in graded:
            points = exact(entry.data["grade_item"]["max_grade"])
            if points is None:
                return None
            try:
                total += points
            except Inexact:
                return None
        return total


def _points(entry: Entry) -> str:
    return str(entry.data["grade_item"]["max_grade"])


def _not_checked(text: str) -> Result:
    return Result(RULE, State.NOT_CHECKED, None, text, reason_code="null_value")

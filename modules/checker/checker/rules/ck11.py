"""CK-11: practice (H5P) activity with a grade item (checker design §3.4; PRD B7)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry, activities
from .result import Result, State

RULE = "CK-11"


def ck11(model: Mapping[str, Any]) -> list[Result]:
    return [_judge(entry) for entry in activities(model, "h5p")]


def _judge(entry: Entry) -> Result:
    if entry.data["grade_item"] is None:
        return Result(RULE, State.PASS, entry.item)
    return Result(
        RULE,
        State.FINDING,
        entry.item,
        messages.CK11_FINDING.format(name=entry.name),
        messages.CK11_FIX,
    )

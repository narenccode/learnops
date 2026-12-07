"""CK-10: graded assignment without marking workflow (checker design §3.4; PRD B1.2 rule 4)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry, activities
from .result import Result, State

RULE = "CK-10"


def ck10(model: Mapping[str, Any]) -> list[Result]:
    """Only graded assignments are judged: `grade_item` null means grade None (§12 item 33)."""
    from_package = model["source"]["kind"] == "package"
    return [
        _judge(entry, from_package)
        for entry in activities(model, "assignment")
        if entry.data["grade_item"] is not None
    ]


def _judge(entry: Entry, from_package: bool) -> Result:
    workflow = entry.data["marking_workflow"]
    if workflow is None:
        if from_package:
            code, text = "package_model_lacks_data", messages.CK10_PACKAGE
        else:
            code, text = "null_value", messages.CK10_UNKNOWN
        return Result(
            RULE,
            State.NOT_CHECKED,
            entry.item,
            text.format(name=entry.name),
            reason_code=code,
        )
    if workflow:
        return Result(RULE, State.PASS, entry.item)
    return Result(
        RULE,
        State.FINDING,
        entry.item,
        messages.CK10_FINDING.format(name=entry.name),
        messages.CK10_FIX,
    )

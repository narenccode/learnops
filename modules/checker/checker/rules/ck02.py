"""CK-02: a completion rule that can never be met (checker design §3.4)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry, entries
from .result import Result, State

RULE = "CK-02"
NO_SUBMISSION = ("page", "url", "label")  # the types the design names
SUBMITS = ("assignment",)


def impossible(activity: Mapping[str, Any]) -> list[str]:
    """What the completion rule asks for that this activity can never give."""
    completion = activity["completion"]
    if completion["tracking"] != "automatic":
        return []  # the conditions of a manual or untracked activity are not applied
    asked = []
    if completion.get("submit") and activity["type"] in NO_SUBMISSION:
        asked.append(messages.CK02_SUBMIT)
    if activity["grade_item"] is None:
        if completion.get("use_grade"):
            asked.append(messages.CK02_USE_GRADE)
        if completion.get("pass_grade"):
            asked.append(messages.CK02_PASS_GRADE)
    return asked


def ck02(model: Mapping[str, Any]) -> list[Result]:
    """One result per activity whose completion asks for a submission or a grade."""
    judged = (e for e in entries(model) if e.kind and _asks(e.data["completion"]))
    return [_judge(entry) for entry in judged]


def _asks(completion: Mapping[str, Any]) -> bool:
    wanted = ("submit", "use_grade", "pass_grade")
    return completion["tracking"] == "automatic" and any(
        completion.get(k) for k in wanted
    )


def _judge(entry: Entry) -> Result:
    asked = impossible(entry.data)
    if asked:
        text = messages.CK02_FINDING.format(
            name=entry.name, condition=messages.CK02_AND.join(asked)
        )
        return Result(
            RULE,
            State.FINDING,
            entry.item,
            text,
            messages.CK02_FIX.format(name=entry.name),
        )
    if entry.data["completion"].get("submit") and entry.kind not in SUBMITS:
        return Result(
            RULE,
            State.NOT_CHECKED,
            entry.item,
            messages.CK02_UNSURE.format(name=entry.name, type=entry.kind),
            reason_code="unsupported_condition",
        )
    return Result(RULE, State.PASS, entry.item)

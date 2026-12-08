"""CK-04: an unlock rule refers to a missing activity (checker design §3.4)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .result import Result, State
from .unlock import nodes, waits

RULE = "CK-04"


def ck04(model: Mapping[str, Any]) -> list[Result]:
    """One result per section or activity that has a completion condition."""
    course = nodes(model)
    missing: dict[tuple[int, int], bool] = {}
    for wait in waits(model):
        missing[wait.holder] = missing.get(wait.holder, False) or wait.target is None
    return [
        Result(
            RULE,
            State.FINDING,
            course[node].item,
            messages.CK04_FINDING.format(name=course[node].name),
            messages.CK04_FIX,
        )
        if broken
        else Result(RULE, State.PASS, course[node].item)
        for node, broken in missing.items()
    ]

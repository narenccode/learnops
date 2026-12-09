"""CK-13: an activity used in an unlock rule has no completion tracking (checker design §3.4)."""

from collections.abc import Mapping
from typing import Any

from contracts.availability import PREVIOUS_ACTIVITY

from .. import messages
from .result import Result, State
from .unlock import Node, nodes, waits

RULE = "CK-13"


def ck13(model: Mapping[str, Any]) -> list[Result]:
    """One result per activity named by `cm`. `cm = -1` skips untracked activities by definition."""
    course = nodes(model)
    named: dict[Node, set[Node]] = {}
    for wait in waits(model):
        if wait.target is not None and wait.cm != PREVIOUS_ACTIVITY:
            named.setdefault(wait.target, set()).add(wait.holder)
    results: list[Result] = []
    for node, entry in course.items():
        if node not in named:
            continue
        if entry.data["completion"]["tracking"] != "none":
            results.append(Result(RULE, State.PASS, entry.item))
            continue
        dependants = ", ".join(e.name for n, e in course.items() if n in named[node])
        results.append(
            Result(
                RULE,
                State.FINDING,
                entry.item,
                messages.CK13_FINDING.format(name=entry.name, dependants=dependants),
                messages.CK13_FIX.format(name=entry.name),
            )
        )
    return results

"""CK-01: a section or activity no learner can reach (checker design §3.4, §3.5).

The root cause is reported once: an item that is unreachable only because of a CK-02, CK-04, CK-05
or CK-13 finding is listed as explained by it, not as a CK-01 finding (guide, §12 items 13, 24).
"""

from collections.abc import Mapping
from datetime import date
from typing import Any

from .. import messages
from .ck02 import impossible
from .ck05 import proven_circles
from .items import Entry
from .result import Result, State
from .simulate import Simulation, simulate
from .unlock import PREVIOUS, SECTION, Node, Wait, nodes

RULE = "CK-01"
# The simulation re-judges every item on every pass: a few thousand items would take minutes.
MAX_ITEMS = 1000


def ck01(model: Mapping[str, Any], as_of: date) -> list[Result]:
    """One result per section and activity that is not hidden on purpose."""
    course = nodes(model)
    if len(course) > MAX_ITEMS:
        return [
            _not_run(messages.CK01_TOO_MANY.format(count=len(course), limit=MAX_ITEMS))
        ]
    try:
        return _judge(model, course, as_of)
    except RecursionError:  # the causes of a finding are followed one call per link
        return [_not_run(messages.CK01_TOO_DEEP)]


def _not_run(message: str) -> Result:
    return Result(
        RULE, State.NOT_CHECKED, None, message, reason_code="course_too_large"
    )


def _judge(model: Mapping[str, Any], course: "Course", as_of: date) -> list[Result]:
    run = simulate(model, as_of)
    circles = proven_circles(model)
    results = []
    for node, entry in course.items():
        if node in run.hidden:
            continue
        if node in run.opened:
            results.append(Result(RULE, State.PASS, entry.item))
        elif node in run.maybe_open:
            code = _why_unknown(node, course, run, set())
            text = messages.CK01_UNKNOWN.format(name=entry.name)
            results.append(
                Result(RULE, State.NOT_CHECKED, entry.item, text, reason_code=code)
            )
        else:
            results.append(
                _unreachable(entry, _causes(node, course, run, circles, set()))
            )
    return results


def _unreachable(entry: Entry, causes: set[str] | None) -> Result:
    if causes:
        rules = tuple(sorted(causes))
        text = messages.CK01_EXPLAINED.format(name=entry.name, rules=", ".join(rules))
        return Result(RULE, State.EXPLAINED, entry.item, text, explained_by=rules)
    return Result(
        RULE,
        State.FINDING,
        entry.item,
        messages.CK01_FINDING.format(name=entry.name),
        messages.CK01_FIX.format(name=entry.name),
    )


Course = dict[Node, Entry]


def _causes(
    node: Node,
    course: Course,
    run: Simulation,
    circles: list[set[Node]],
    seen: set[Node],
) -> set[str] | None:
    """The findings that explain why `node` is unreachable, or None when something else does."""
    if node in seen:
        return None  # a circle that CK-05 did not prove
    seen = seen | {node}

    def blocked(condition: object) -> set[str] | None:
        """For a condition that is proven false: every false part needs a finding."""
        if isinstance(condition, dict) and condition.get("type") == "completion":
            return waiting(run.by_condition[id(condition)])
        if not isinstance(condition, dict) or condition.get("type") is not None:
            return None
        false = [c for c in condition.get("c", []) if not run.truth(c)[1]]
        return _union([blocked(c) for c in false])

    def waiting(wait: Wait) -> set[str] | None:
        if wait.target is None:
            return {"CK-04"}
        target = course[wait.target].data
        found = set()
        if any(wait.holder in c and wait.target in c for c in circles):
            found.add("CK-05")
        if target["completion"]["tracking"] == "none" and wait.cm != PREVIOUS:
            found.add("CK-13")
        if impossible(target):
            found.add("CK-02")
        if found or wait.target in run.maybe_open:
            return found or None
        return _causes(wait.target, course, run, circles, seen)

    parts: list[set[str] | None] = []
    section = (node[0], SECTION)
    if node != section and section not in run.maybe_open:
        parts.append(_causes(section, course, run, circles, seen))
    own = course[node].data["availability"]
    if not run.truth(own)[1]:
        parts.append(blocked(own))
    return _union(parts)


def _union(parts: list[set[str] | None]) -> set[str] | None:
    """None when there is nothing to explain with, or any part has another cause."""
    found: set[str] = set()
    for part in parts:
        if part is None:
            return None
        found |= part
    return found or None


def _why_unknown(node: Node, course: Course, run: Simulation, seen: set[Node]) -> str:
    """The reason code of the first thing that could not be evaluated (§3.6)."""
    seen.add(node)
    section = (node[0], SECTION)
    for holder in dict.fromkeys((section, node)):
        if course[holder].data["visible"] is None:
            return "null_value"
        stack: list[object] = [course[holder].data["availability"]]
        while stack:
            condition = stack.pop(0)
            if not isinstance(condition, dict) or run.truth(condition)[0]:
                continue
            if condition.get("type") == "grade":
                return "grade_condition"
            if condition.get("type") == "completion":
                wait = run.by_condition[id(condition)]
                if wait.expected in (2, 3):
                    return "grade_based_completion"
                if wait.target is not None and wait.target in run.hidden:
                    return "hidden_item"
                if wait.target is not None:
                    rule = course[wait.target].data["completion"]
                    if rule.get("use_grade") or rule.get("pass_grade"):
                        return "grade_based_completion"
                    if wait.target not in run.opened and wait.target not in seen:
                        return _why_unknown(wait.target, course, run, seen)
            children = condition.get("c")
            if isinstance(children, list):
                stack.extend(children)
    return "unsupported_condition"

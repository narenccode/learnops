"""CK-05: unlock rules that wait for each other (checker design §3.4)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry
from .result import Result, State
from .unlock import SECTION, Node, Wait, nodes, waits

RULE = "CK-05"
COMPLETE = 1  # Moodle's `e`: waits for "complete"
Graph = dict[Node, set[Node]]


def proven_circles(model: Mapping[str, Any]) -> list[set[Node]]:
    """The circles CK-05 reports: every condition in them is required and waits for "complete"."""
    return _circles(_graph(nodes(model), _required(waits(model))))


def _required(found: list[Wait]) -> list[Wait]:
    return [w for w in found if w.required and w.expected == COMPLETE]


def ck05(model: Mapping[str, Any]) -> list[Result]:
    """A circle is a finding only when every condition in it is required: "so none of them can
    open" is not proven for a circle that has an "or" or a negated group in it. That one is
    `not checked`, and so is one that waits for "passed" or "failed" (`e` 2 or 3): the design
    has not settled how those are evaluated. An activity also waits for its section to open."""
    course = nodes(model)
    found = waits(model)
    required = _required(found)
    possible = [w for w in found if w.expected != 0]
    results: list[Result] = []
    proven: set[Node] = set()
    reported: set[Node] = set()  # named in a finding or given its own `not checked`
    for circle in _circles(_graph(course, required)):
        proven |= circle
        holders = _holders(course, required, circle)
        reported.update(holders)
        names = [course[node] for node in holders]
        text = (
            messages.CK05_SELF.format(name=names[0].name)
            if len(names) == 1
            else messages.CK05_FINDING.format(names=_listed([e.name for e in names]))
        )
        results.append(
            Result(RULE, State.FINDING, names[0].item, text, messages.CK05_FIX)
        )
    for circle in _circles(_graph(course, possible)):
        # Every item of the circle that is not already in a proven one gets its own result, so
        # none disappears from the report.
        for node in _holders(course, possible, circle - proven, circle):
            reported.add(node)
            entry = course[node]
            results.append(
                Result(
                    RULE,
                    State.NOT_CHECKED,
                    entry.item,
                    messages.CK05_UNSURE.format(name=entry.name),
                    reason_code="unsupported_condition",
                )
            )
    for node in dict.fromkeys(w.holder for w in found):
        if node not in reported:
            results.append(Result(RULE, State.PASS, course[node].item))
    return results


def _graph(course: dict[Node, Entry], conditions: list[Wait]) -> Graph:
    graph: Graph = {node: set() for node in course}
    for node in course:
        if node[1] != SECTION:
            graph[node].add((node[0], SECTION))
    for wait in conditions:
        if wait.target is not None:
            graph[wait.holder].add(wait.target)
    return graph


def _circles(graph: Graph) -> list[set[Node]]:
    """Groups of nodes that all reach each other, in course order. Courses are small."""
    reach = {node: _reachable(graph, node) for node in graph}
    circles: list[set[Node]] = []
    seen: set[Node] = set()
    for node in graph:
        if node in reach[node] and node not in seen:
            circle = {other for other in reach[node] if node in reach[other]}
            seen |= circle
            circles.append(circle)
    return circles


def _reachable(graph: Graph, start: Node) -> set[Node]:
    found: set[Node] = set()
    queue = list(graph[start])
    while queue:
        node = queue.pop()
        if node not in found:
            found.add(node)
            queue.extend(graph[node])
    return found


def _holders(
    course: dict[Node, Entry],
    conditions: list[Wait],
    wanted: set[Node],
    circle: set[Node] | None = None,
) -> list[Node]:
    """The `wanted` items whose own condition is part of the circle, in course order."""
    inside = wanted if circle is None else circle
    holding = {
        w.holder for w in conditions if w.holder in wanted and w.target in inside
    }
    return [node for node in course if node in holding]


def _listed(names: list[str]) -> str:
    return messages.LIST_LAST.format(first=", ".join(names[:-1]), last=names[-1])

"""CK-05: unlock rules that wait for each other (checker design §3.4)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry
from .result import Result, State
from .unlock import SECTION, WAITS_FOR_COMPLETION, Node, Wait, nodes, waits

RULE = "CK-05"
Graph = dict[Node, set[Node]]


def ck05(model: Mapping[str, Any]) -> list[Result]:
    """A circle is a finding only when every condition in it is required: "so none of them can
    open" is not proven for a circle that has an "or" or a negated group in it. That one is
    `not checked`. An activity also waits for its section to open."""
    course = nodes(model)
    found = waits(model)
    required = [w for w in found if w.required and w.expected in WAITS_FOR_COMPLETION]
    possible = [w for w in found if w.expected != 0]
    results: list[Result] = []
    proven: set[Node] = set()
    for circle in _circles(_graph(course, required)):
        proven |= circle
        names = _holders(course, required, circle)
        text = (
            messages.CK05_SELF.format(name=names[0].name)
            if len(names) == 1
            else messages.CK05_FINDING.format(names=_listed([e.name for e in names]))
        )
        results.append(
            Result(RULE, State.FINDING, names[0].item, text, messages.CK05_FIX)
        )
    involved = set(proven)
    for circle in _circles(_graph(course, possible)):
        involved |= circle
        if circle & proven:
            continue
        first = _holders(course, possible, circle)[0]
        results.append(
            Result(
                RULE,
                State.NOT_CHECKED,
                first.item,
                messages.CK05_UNSURE.format(name=first.name),
                reason_code="unsupported_condition",
            )
        )
    for node in dict.fromkeys(w.holder for w in found):
        if node not in involved:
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
    course: dict[Node, Entry], conditions: list[Wait], circle: set[Node]
) -> list[Entry]:
    """The items of the circle whose own condition is part of it, in course order."""
    holding = {
        w.holder for w in conditions if w.holder in circle and w.target in circle
    }
    return [entry for node, entry in course.items() if node in holding]


def _listed(names: list[str]) -> str:
    return messages.LIST_LAST.format(first=", ".join(names[:-1]), last=names[-1])

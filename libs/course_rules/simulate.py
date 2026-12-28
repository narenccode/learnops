"""The learner-path simulation (FR-C-02; checker design §3.5).

Every answer has three values, held as two: is it *surely* so (and from when to when), and is it
*possibly* so. A learner starts with nothing completed; the answers only improve until nothing
changes, so a circle of conditions never opens. An item that is not even possibly open is
unreachable; this never guesses. Times are kept because "complete X before Friday" needs X to be
completable before Friday.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from .ck02 import SUBMITS, impossible
from .unlock import SECTION, Node, Wait, nodes, waits

Span = tuple[int, int]  # surely true from this instant until that one
Truth = tuple[Span | None, bool]  # surely (None: not sure), possibly
FOREVER = 2**62
ALWAYS: Span = (0, FOREVER)
TRUE: Truth = (ALWAYS, True)
FALSE: Truth = (None, False)
UNKNOWN: Truth = (None, True)
HOUR = 3600


@dataclass(frozen=True)
class Simulation:
    opened: tuple[
        Node, ...
    ]  # surely reachable, in the order they open: the learner's path
    maybe_open: frozenset[Node]  # not proven unreachable
    sure_done: Mapping[Node, int]  # the earliest instant it is surely completed
    maybe_done: frozenset[Node]
    hidden: frozenset[Node]  # hidden on purpose: not judged
    day: tuple[int, int]  # earliest and latest instant the run date can start
    by_condition: Mapping[int, Wait]

    def truth(self, availability: object) -> Truth:
        return _truth(availability, self)


def simulate(model: Mapping[str, Any], as_of: date) -> Simulation:
    course = nodes(model)
    hidden = frozenset(
        node
        for node, entry in course.items()
        if entry.data["visible"] is False
        or course[(node[0], SECTION)].data["visible"] is False
    )
    activities = [node for node in course if node[1] != SECTION]
    opened: dict[Node, None] = {}
    maybe_open: set[Node] = set()
    sure_done: dict[Node, int] = {}
    maybe_done: set[Node] = {node for node in activities if node in hidden}
    found = {id(wait.condition): wait for wait in waits(model)}
    day = _day(as_of, model["source"].get("timezone"))
    while True:
        before = (len(opened), len(maybe_open), dict(sure_done), len(maybe_done))
        now = Simulation(
            tuple(opened), frozenset(maybe_open), dict(sure_done),
            frozenset(maybe_done), hidden, day, found,
        )  # fmt: skip
        for node, entry in course.items():
            if node in hidden:
                continue
            section = course[(node[0], SECTION)]
            together = [section.data["availability"]]
            if node[1] != SECTION:
                together.append(entry.data["availability"])
            # Judged as one "and": a section's window and an activity's must also overlap.
            surely, possibly = now.truth({"op": "&", "c": together})
            known = entry.data["visible"] is True and section.data["visible"] is True
            if surely and known:
                opened.setdefault(node)
            if possibly:
                maybe_open.add(node)
            if node[1] != SECTION:
                done = _completes(entry.data)
                if surely and known and done[0]:
                    sure_done[node] = min(surely[0], sure_done.get(node, FOREVER))
                if node in maybe_open and done[1]:
                    maybe_done.add(node)
        if before == (len(opened), len(maybe_open), sure_done, len(maybe_done)):
            return now


def _completes(activity: Mapping[str, Any]) -> Truth:
    """Can a learner alone complete this open activity (§3.5 table)?"""
    completion = activity["completion"]
    if completion["tracking"] == "manual":
        return TRUE
    if completion["tracking"] == "none" or impossible(activity):
        return FALSE
    parts: list[Truth] = []
    if completion.get("view"):
        parts.append(TRUE)
    if completion.get("submit"):
        parts.append(TRUE if activity["type"] in SUBMITS else UNKNOWN)
    if completion.get("use_grade") or completion.get("pass_grade"):
        parts.append(UNKNOWN)  # a mentor gives the grade
    return _all(parts) if parts else UNKNOWN


def _truth(node: object, now: Simulation) -> Truth:
    if node is None:
        return TRUE
    if not isinstance(node, dict):
        return UNKNOWN
    kind = node.get("type")
    if kind == "completion":
        return _completion(now.by_condition[id(node)], now)
    if kind == "date":
        return _date(node, now.day)
    children = node.get("c")
    if kind is not None or not isinstance(children, list):
        return UNKNOWN  # grade, group, profile or a type we do not know
    if node.get("op") not in ("&", "|"):
        return UNKNOWN  # negated groups
    parts = [_truth(child, now) for child in children]
    if node["op"] == "|":
        if not parts:
            return TRUE
        spans = [span for span, _ in parts if span]
        earliest = min(spans, key=lambda span: (span[0], -span[1])) if spans else None
        return (earliest, any(possibly for _, possibly in parts))
    leaves = list(_flat(children))
    if _windows_miss(leaves):
        return FALSE
    surely, possibly = _all(parts)
    return (None if _not_yet_unsure(leaves) else surely, possibly)


def _flat(children: list[object]) -> Iterator[object]:
    """The conditions that all have to hold, with nested "and" groups opened."""
    for child in children:
        if (
            isinstance(child, dict)
            and child.get("type") is None
            and child.get("op") == "&"
        ):
            yield from _flat(child.get("c") or [])
        else:
            yield child


def _all(parts: list[Truth]) -> Truth:
    """All of them: sure from the latest start until the earliest end, if that leaves any time."""
    possibly = all(maybe for _, maybe in parts)
    spans = [span for span, _ in parts if span]
    if len(spans) < len(parts):
        return (None, possibly)
    start = max((span[0] for span in spans), default=0)
    end = min((span[1] for span in spans), default=FOREVER)
    return ((start, end) if start < end else None, possibly)


def _completion(wait: Wait, now: Simulation) -> Truth:
    if wait.target is None:
        return FALSE
    if wait.expected == 0:
        return TRUE  # "not complete": nothing is completed at the start
    if wait.expected == 1:
        since = now.sure_done.get(wait.target) if wait.target else None
        span = None if since is None else (since, FOREVER)
        return (span, wait.target in now.maybe_done)
    return UNKNOWN  # pass or fail needs a mentor's grade


def _date(node: Mapping[str, Any], day: tuple[int, int]) -> Truth:
    moment, direction = node.get("t"), node.get("d")
    if type(moment) is not int or direction not in (">=", "<"):
        return UNKNOWN
    if direction == ">=":
        return ((moment, FOREVER), True)  # a date to wait for arrives
    if moment <= day[0]:
        return FALSE  # the window has closed
    return ((day[1], moment), True) if moment > day[1] else UNKNOWN


def _day(as_of: date, timezone: str | None) -> tuple[int, int]:
    """The start of the run date. Without a site timezone it can be any of them."""
    if timezone:
        start = int(datetime.combine(as_of, time(), ZoneInfo(timezone)).timestamp())
        return (start, start)
    start = int(datetime.combine(as_of, time(), UTC).timestamp())
    return (start - 14 * HOUR, start + 12 * HOUR)


def _windows_miss(children: list[object]) -> bool:
    """ "From" and "until" dates joined by "and" that can never both hold."""
    dates = [c for c in children if isinstance(c, dict) and c.get("type") == "date"]
    lows = [c["t"] for c in dates if c.get("d") == ">=" and type(c.get("t")) is int]
    highs = [c["t"] for c in dates if c.get("d") == "<" and type(c.get("t")) is int]
    return bool(lows and highs) and max(lows) >= min(highs)


def _not_yet_unsure(children: list[object]) -> bool:
    """ "Not yet complete" next to a completion that is waited for may only hold before it."""
    expected = [
        c.get("e")
        for c in children
        if isinstance(c, dict) and c.get("type") == "completion"
    ]
    return 0 in expected and any(value != 0 for value in expected)

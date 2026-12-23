"""The G-4 figures from the rows of a sheet (design §11.2, Q46). Standard library only."""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass
from typing import Final

from .. import messages
from .sheet import Row

TARGET_REDUCTION: Final = 0.5  # PRD G-4: at least 50 % less grading time
RESAMPLES: Final = 2000
INTERVAL_SEED: Final = 1  # fixed, so the same sheet always gives the same interval


@dataclass(frozen=True)
class Pair:
    submission: str
    manual: float
    assisted: float
    first: str  # the mode done in session 1


@dataclass(frozen=True)
class Figures:
    pairs: int
    manual_median: float
    assisted_median: float
    reduction: float
    interval: tuple[float, float] | None
    manual_first: int
    assisted_first: int
    counterbalanced: bool
    reduction_manual_first: float | None
    reduction_assisted_first: float | None
    idle_gaps: int
    idle_seconds: float
    machine_median: float | None
    machine_count: int
    meets_target: bool


def pair_rows(rows: list[Row]) -> tuple[list[Pair], list[str]]:
    """One manual and one assisted row per submission, done in different sessions.

    Anything else is reported and left out; the pass rule is on the same submissions (Q46)."""
    problems: list[str] = []
    seen: dict[tuple[str, str], Row] = {}
    by_submission: dict[str, dict[str, Row]] = {}
    for row in rows:
        key = (row.submission, row.mode)
        if key in seen:
            problems.append(
                messages.TIMING_DUPLICATE.format(
                    line=row.line,
                    submission=row.submission,
                    mode=row.mode,
                    first=seen[key].line,
                )
            )
            continue
        seen[key] = row
        by_submission.setdefault(row.submission, {})[row.mode] = row
    pairs: list[Pair] = []
    for submission, modes in sorted(by_submission.items()):
        if len(modes) < 2:
            only = next(iter(modes))
            problems.append(
                messages.TIMING_UNPAIRED.format(submission=submission, mode=only)
            )
            continue
        manual, assisted = modes["manual"], modes["assisted"]
        if manual.session == assisted.session:
            problems.append(messages.TIMING_SAME_SESSION.format(submission=submission))
            continue
        first = "manual" if manual.session == 1 else "assisted"
        pairs.append(
            Pair(submission, manual.active_seconds, assisted.active_seconds, first)
        )
    return pairs, problems


def _reduction(pairs: list[Pair]) -> float:
    manual = statistics.median(p.manual for p in pairs)
    assisted = statistics.median(p.assisted for p in pairs)
    return 1 - assisted / manual


def _interval(pairs: list[Pair]) -> tuple[float, float] | None:
    if len(pairs) < 2:
        return None
    rng = random.Random(INTERVAL_SEED)
    values = sorted(
        _reduction([rng.choice(pairs) for _ in pairs]) for _ in range(RESAMPLES)
    )
    return values[int(0.025 * RESAMPLES)], values[int(0.975 * RESAMPLES) - 1]


def figures(rows: list[Row], pairs: list[Pair]) -> Figures:
    used = {p.submission for p in pairs}
    counted = [r for r in rows if r.submission in used]
    manual_first = [p for p in pairs if p.first == "manual"]
    assisted_first = [p for p in pairs if p.first == "assisted"]
    machine = [
        r.machine_seconds
        for r in counted
        if r.mode == "assisted" and r.machine_seconds is not None
    ]
    reduction = _reduction(pairs)
    balanced = abs(len(manual_first) - len(assisted_first)) <= 1
    return Figures(
        pairs=len(pairs),
        manual_median=statistics.median(p.manual for p in pairs),
        assisted_median=statistics.median(p.assisted for p in pairs),
        reduction=reduction,
        interval=_interval(pairs),
        manual_first=len(manual_first),
        assisted_first=len(assisted_first),
        counterbalanced=balanced,
        reduction_manual_first=_reduction(manual_first) if manual_first else None,
        reduction_assisted_first=_reduction(assisted_first) if assisted_first else None,
        idle_gaps=sum(r.idle_gaps for r in counted),
        idle_seconds=sum(r.idle_seconds for r in counted),
        machine_median=statistics.median(machine) if machine else None,
        machine_count=len(machine),
        meets_target=reduction >= TARGET_REDUCTION,
    )

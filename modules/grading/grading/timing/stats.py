"""The G-4 figures from the rows of a sheet (design §11.2, Q46). Standard library only.

Only `valid` attempts are timed and paired; an `invalid` attempt never pairs, but is kept and listed. The actual
order of a pair is read from the two `start` times; the assigned order comes from the plan file, when one is given.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass
from typing import Final

from .. import messages
from .sheet import MODES, Row

TARGET_REDUCTION: Final = 0.5  # PRD G-4: at least 50 % less grading time
RESAMPLES: Final = 2000
INTERVAL_SEED: Final = 1  # fixed, so the same sheet always gives the same interval


@dataclass(frozen=True)
class Pair:
    submission: str
    manual: float
    assisted: float
    first: str  # the actual order: the mode whose valid attempt started first
    assigned: str | None  # the plan's first mode; None when no plan was given
    exposed: bool  # an invalid attempt came before the later valid one: an exposure the plan did not count on
    rerun: bool  # some attempt of this submission is a rerun (attempt 2 or more)
    same_mentor: bool


@dataclass(frozen=True)
class Invalid:
    submission: str
    mode: str
    attempt: int
    reason: str
    authorised_by: str


@dataclass(frozen=True)
class Figures:
    pairs: int
    manual_median: float
    assisted_median: float
    reduction: float
    interval: tuple[float, float] | None
    manual_first: int  # the actual order
    assisted_first: int
    counterbalanced: bool  # by the actual order
    reduction_manual_first: float | None  # by actual order
    reduction_assisted_first: float | None
    idle_gaps: int
    idle_seconds: float
    machine_median: float | None
    machine_count: int
    meets_target: bool
    plan_given: bool
    assigned_manual_first: int
    assigned_assisted_first: int
    reduction_assigned_manual_first: float | None
    reduction_assigned_assisted_first: float | None
    assigned_counterbalanced: bool | None  # by the plan; None without one
    assigned_gap_points: (
        float | None
    )  # manual-first minus assisted-first reduction, in percentage points
    differing: tuple[str, ...]  # submissions whose assigned and actual order differ
    exposed_pairs: int
    reduction_without_exposed: float | None
    rerun_pairs: int
    reduction_without_rerun: float | None
    same_mentor_pairs: int
    different_mentor_pairs: int
    invalid: tuple[Invalid, ...]


def _zones_mixed(attempts: list[Row]) -> bool:
    return len({row.start.tzinfo is None for row in attempts}) > 1


def pair_rows(
    rows: list[Row], plan: dict[str, str] | None = None
) -> tuple[list[Pair], list[str]]:
    """One valid manual and one valid assisted attempt per submission.

    Anything else is reported and left out; the pass rule is on the same submissions (Q46)."""
    problems: list[str] = []
    seen: dict[tuple[str, str, int], Row] = {}
    by_submission: dict[str, list[Row]] = {}
    for row in rows:
        key = (row.submission, row.mode, row.attempt)
        if key in seen:
            problems.append(
                messages.TIMING_DUPLICATE.format(
                    line=row.line,
                    submission=row.submission,
                    mode=row.mode,
                    attempt=row.attempt,
                    first=seen[key].line,
                )
            )
            continue
        seen[key] = row
        by_submission.setdefault(row.submission, []).append(row)
    pairs: list[Pair] = []
    for submission, attempts in sorted(by_submission.items()):
        pair, why = _pair(submission, attempts, plan)
        if pair is not None:
            pairs.append(pair)
        problems.extend(why)
    return pairs, problems


def _pair(
    submission: str, attempts: list[Row], plan: dict[str, str] | None
) -> tuple[Pair | None, list[str]]:
    valid: dict[str, list[Row]] = {mode: [] for mode in MODES}
    for row in attempts:
        if row.status == "valid":
            valid[row.mode].append(row)
    problems = [
        messages.TIMING_TWO_VALID.format(submission=submission, mode=mode)
        for mode in MODES
        if len(valid[mode]) > 1
    ]
    problems += [
        messages.TIMING_UNPAIRED.format(submission=submission, mode=mode)
        for mode in MODES
        if not valid[mode]
    ]
    if _zones_mixed(attempts):
        problems.append(messages.TIMING_MIXED_ZONES.format(submission=submission))
    if plan is not None and submission not in plan:
        problems.append(messages.TIMING_NOT_IN_PLAN.format(submission=submission))
    if problems:
        return None, problems
    manual, assisted = valid["manual"][0], valid["assisted"][0]
    if manual.start == assisted.start:
        return None, [messages.TIMING_SAME_START.format(submission=submission)]
    first = "manual" if manual.start < assisted.start else "assisted"
    later = max(manual.start, assisted.start)
    return (
        Pair(
            submission,
            manual.active_seconds,
            assisted.active_seconds,
            first,
            plan[submission] if plan is not None else None,
            any(r.status == "invalid" and r.start < later for r in attempts),
            any(r.attempt > 1 for r in attempts),
            manual.mentor == assisted.mentor,
        ),
        [],
    )


def _reduction(pairs: list[Pair]) -> float:
    manual = statistics.median(p.manual for p in pairs)
    assisted = statistics.median(p.assisted for p in pairs)
    return 1 - assisted / manual


def _reduction_or_none(pairs: list[Pair]) -> float | None:
    return _reduction(pairs) if pairs else None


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
    counted = [r for r in rows if r.submission in used and r.status == "valid"]
    manual_first = [p for p in pairs if p.first == "manual"]
    assisted_first = [p for p in pairs if p.first == "assisted"]
    plan_given = all(p.assigned is not None for p in pairs)
    assigned_manual = [p for p in pairs if p.assigned == "manual"]
    assigned_assisted = [p for p in pairs if p.assigned == "assisted"]
    machine = [
        r.machine_seconds
        for r in counted
        if r.mode == "assisted" and r.machine_seconds is not None
    ]
    reduction = _reduction(pairs)
    assigned_manual_reduction = _reduction_or_none(assigned_manual)
    assigned_assisted_reduction = _reduction_or_none(assigned_assisted)
    gap = (
        (assigned_manual_reduction - assigned_assisted_reduction) * 100
        if assigned_manual_reduction is not None
        and assigned_assisted_reduction is not None
        else None
    )
    exposed = [p for p in pairs if p.exposed]
    return Figures(
        pairs=len(pairs),
        manual_median=statistics.median(p.manual for p in pairs),
        assisted_median=statistics.median(p.assisted for p in pairs),
        reduction=reduction,
        interval=_interval(pairs),
        manual_first=len(manual_first),
        assisted_first=len(assisted_first),
        counterbalanced=abs(len(manual_first) - len(assisted_first)) <= 1,
        reduction_manual_first=_reduction_or_none(manual_first),
        reduction_assisted_first=_reduction_or_none(assisted_first),
        idle_gaps=sum(r.idle_gaps for r in counted),
        idle_seconds=sum(r.idle_seconds for r in counted),
        machine_median=statistics.median(machine) if machine else None,
        machine_count=len(machine),
        meets_target=reduction >= TARGET_REDUCTION,
        plan_given=plan_given,
        assigned_manual_first=len(assigned_manual),
        assigned_assisted_first=len(assigned_assisted),
        reduction_assigned_manual_first=assigned_manual_reduction,
        reduction_assigned_assisted_first=assigned_assisted_reduction,
        assigned_counterbalanced=(
            abs(len(assigned_manual) - len(assigned_assisted)) <= 1
            if plan_given
            else None
        ),
        assigned_gap_points=gap,
        differing=tuple(
            p.submission for p in pairs if p.assigned and p.assigned != p.first
        ),
        exposed_pairs=len(exposed),
        reduction_without_exposed=_reduction_or_none(
            [p for p in pairs if not p.exposed]
        ),
        rerun_pairs=sum(1 for p in pairs if p.rerun),
        reduction_without_rerun=_reduction_or_none([p for p in pairs if not p.rerun]),
        same_mentor_pairs=sum(1 for p in pairs if p.same_mentor),
        different_mentor_pairs=sum(1 for p in pairs if not p.same_mentor),
        invalid=tuple(
            Invalid(r.submission, r.mode, r.attempt, r.reason, r.authorised_by)
            for r in rows
            if r.status == "invalid"
        ),
    )

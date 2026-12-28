"""The comparison measures for grading drafts (design §11.2, Q44 to Q48: provisional, for the pilot).

Pure functions: nothing here calls a model, reads a file or logs. The measures are:

- band (Q44): 10 % of the assignment's total points; "within one band" means the band indexes of
  the draft total and the reference total differ by at most 1. Exact band, mean absolute error in
  points, the share more than two bands above the reference (leniency) are reported too;
- wrong by score (Q48, the score part): a criterion score off by more than 1 point (criteria worth
  up to 4) or more than 25 % of its points (larger criteria). The other part of the rule, a blinded
  mentor judging evidence or feedback, is not computed here;
- reliability: a draft with an unavailable criterion has no total and is left out of agreement; a
  transport failure is counted as reliability, never as a wrong answer;
- cost: the sum of `cost_estimate` of the call that gave each draft, so a retried attempt is not
  counted twice; calls with no cost are counted on their own.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median
from typing import Literal

Outcome = Literal["drafted", "partial", "unavailable", "transport_failure"]


@dataclass(frozen=True)
class ItemResult:
    submission_id: str
    outcome: Outcome
    points: tuple[int, ...]
    reference: tuple[float, ...]
    scores: tuple[
        float | None, ...
    ]  # per criterion, None when unavailable or not drafted
    cost_estimate: float | None = None
    latency_ms: int | None = None
    error_type: str | None = None


@dataclass(frozen=True)
class Interval:
    low: float
    high: float


@dataclass(frozen=True)
class Summary:
    items: int
    drafted: int
    partial: int
    unavailable: int
    transport_failures: int
    within_one_band: float | None
    within_one_band_interval: Interval | None
    exact_band: float | None
    mean_absolute_error: float | None
    lenient_over_two_bands: float | None
    criteria_scored: int
    criterion_exact: float | None
    criterion_wrong_by_score: float | None
    cost_total: float
    calls_without_cost: int
    latency_median_ms: float | None


def band(score: float, points_total: int) -> int:
    """The band index, 0 to 9: each band is 10 % of the total; full marks are in the top band."""
    if points_total <= 0:
        raise ValueError("points_total must be positive")
    return min(int(score * 10 // points_total), 9)


def wrong_by_score(score: float, reference: float, points_max: int) -> bool:
    """Q48, score part: more than 1 point off (criteria worth up to 4), else more than 25 %."""
    allowed = 1.0 if points_max <= 4 else 0.25 * points_max
    return abs(score - reference) > allowed


def wilson(successes: int, n: int, z: float = 1.96) -> Interval:
    """The 95 % Wilson score interval, printed next to every rate (Q45)."""
    if n <= 0:
        raise ValueError("n must be positive")
    p = successes / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    denominator = 1 + z * z / n
    return Interval((centre - spread) / denominator, (centre + spread) / denominator)


def _share(count: int, of: int) -> float | None:
    return count / of if of else None


def summarise(results: Sequence[ItemResult]) -> Summary:
    drafted = [r for r in results if r.outcome == "drafted"]
    totals = []
    for r in drafted:
        total = sum(s for s in r.scores if s is not None)
        totals.append(
            (
                band(total, sum(r.points)),
                band(sum(r.reference), sum(r.points)),
                abs(total - sum(r.reference)),
            )
        )
    within = sum(1 for d, ref, _ in totals if abs(d - ref) <= 1)
    criteria = [
        (s, ref, pts)
        for r in results
        if r.outcome in ("drafted", "partial")
        for s, ref, pts in zip(r.scores, r.reference, r.points)
        if s is not None
    ]
    called = [r for r in results if r.outcome != "transport_failure"]
    latencies = [r.latency_ms for r in called if r.latency_ms is not None]
    return Summary(
        items=len(results),
        drafted=len(drafted),
        partial=sum(1 for r in results if r.outcome == "partial"),
        unavailable=sum(1 for r in results if r.outcome == "unavailable"),
        transport_failures=sum(1 for r in results if r.outcome == "transport_failure"),
        within_one_band=_share(within, len(totals)),
        within_one_band_interval=wilson(within, len(totals)) if totals else None,
        exact_band=_share(sum(1 for d, ref, _ in totals if d == ref), len(totals)),
        mean_absolute_error=(sum(e for _, _, e in totals) / len(totals))
        if totals
        else None,
        lenient_over_two_bands=_share(
            sum(1 for d, ref, _ in totals if d - ref > 2), len(totals)
        ),
        criteria_scored=len(criteria),
        criterion_exact=_share(
            sum(1 for s, ref, _ in criteria if s == ref), len(criteria)
        ),
        criterion_wrong_by_score=_share(
            sum(1 for s, ref, pts in criteria if wrong_by_score(s, ref, pts)),
            len(criteria),
        ),
        cost_total=sum(r.cost_estimate for r in called if r.cost_estimate is not None),
        calls_without_cost=sum(1 for r in called if r.cost_estimate is None),
        latency_median_ms=median(latencies) if latencies else None,
    )

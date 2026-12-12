"""CK-08: course completion or badge criteria that name a missing activity (checker design §3.4)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .references import Activities, criteria_sets
from .result import Result, State


def ck08(model: Mapping[str, Any]) -> list[Result]:
    if model["source"]["kind"] == "package":
        return [_skipped(messages.CK08_PACKAGE, "package_model_lacks_data")]
    carried = (model.get("course_completion"), model.get("badges"))
    if None not in carried and not any(c for _, c in criteria_sets(model)):
        # Nothing to judge is not a pass (guide, PR #61, answer A7).
        return [_skipped(messages.CK08_NO_CRITERIA, "no_criteria")]
    activities = Activities(model)
    results: list[Result] = []
    for badge, criteria in criteria_sets(model):
        where = place(badge)
        # One entry per stale criterion, even when it holds both kinds of reference.
        missing = [
            ", ".join(names)
            for criterion in criteria
            if (names := activities.dangling(criterion))
        ]
        if not missing:
            results.append(Result("CK-08", State.PASS, None))
        results.extend(
            Result(
                "CK-08",
                State.FINDING,
                None,
                messages.CK08_FINDING.format(where=where, reference=reference),
                messages.CK08_FIX,
            )
            for reference in missing
        )
    for key, label in (
        ("course_completion", messages.COURSE_COMPLETION),
        ("badges", messages.BADGES),
    ):
        if model.get(key) is None:
            message = messages.CK08_ABSENT.format(what=label)
            results.append(_skipped(message, "null_value"))
    return results


def place(badge: str | None) -> str:
    if badge is None:
        return messages.COURSE_COMPLETION
    return messages.BADGE.format(name=badge)


def _skipped(message: str, reason: str) -> Result:
    return Result("CK-08", State.NOT_CHECKED, None, message, reason_code=reason)

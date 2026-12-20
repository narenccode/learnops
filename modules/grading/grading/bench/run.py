"""One bench run: each grading item through the production `grade_draft` call, then its outcome.

The call is `run_grade_draft`, the draft worker's own, through `model.run` with the configured
provider and call logger: every attempt lands in shared.model_calls like a worker's (PRD B5.3).
Only invalid output and transport failures are caught and counted; anything else is a bug and stops
the run.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import model_interface as model

from ..draft_schemas import GradeDraftInputV1
from ..draft_task import DraftOutputInvalid, GradeDraftRun, run_grade_draft
from .dataset import GradingItem
from .scoring import ItemResult, Outcome

Draft = Callable[[GradeDraftInputV1], GradeDraftRun]


def _failed(item: GradingItem, outcome: Outcome, error: Exception) -> ItemResult:
    return ItemResult(
        item.submission_id,
        outcome,
        item.points,
        item.reference,
        tuple(None for _ in item.keys),
        error_type=type(error).__name__,
    )


def run_item(item: GradingItem, draft: Draft = run_grade_draft) -> ItemResult:
    if item.task_input is None:
        return ItemResult(
            item.submission_id,
            "unavailable",
            item.points,
            item.reference,
            tuple(None for _ in item.keys),
        )
    try:
        result = draft(item.task_input)
    except (model.InvalidOutput, DraftOutputInvalid) as error:
        return _failed(item, "unavailable", error)
    except (model.ProviderUnavailable, model.InvalidMeta) as error:
        return _failed(item, "transport_failure", error)
    by_key = {c.key: c for c in result.validation.criteria}
    scores = tuple(
        by_key[k].score if k in by_key and by_key[k].status == "ok" else None
        for k in item.keys
    )
    cost = result.meta.get("cost_estimate")
    latency = result.meta.get("latency_ms")
    return ItemResult(
        item.submission_id,
        "drafted" if all(s is not None for s in scores) else "partial",
        item.points,
        item.reference,
        scores,
        cost_estimate=float(cost) if isinstance(cost, (int, float)) else None,
        latency_ms=int(latency) if isinstance(latency, int) else None,
    )


def run_items(
    items: Sequence[GradingItem], draft: Draft = run_grade_draft
) -> tuple[list[ItemResult], dict[str, str]]:
    """Every item in order, and the provider, model and prompt version the calls reported."""
    seen: dict[str, str] = {}

    def recording(task_input: GradeDraftInputV1) -> GradeDraftRun:
        result = draft(task_input)
        for field in ("provider", "model", "prompt_version"):
            value = result.meta.get(field)
            if isinstance(value, str) and field not in seen:
                seen[field] = value
        return result

    return [run_item(item, recording) for item in items], seen

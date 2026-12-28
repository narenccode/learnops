"""Code-side validation of a ``grade_draft`` response (design §4.3(d), §9.5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .draft_schemas import GradeDraftInputV1, GradeDraftV1


@dataclass(frozen=True)
class CriterionDraft:
    key: str
    status: Literal["ok", "unavailable"]
    score: float | None
    feedback: str | None
    reason_code: str | None
    flags: tuple[str, ...]
    needs_mentor_attention: bool


@dataclass(frozen=True)
class DraftValidation:
    criteria: tuple[CriterionDraft, ...]
    total: float | None


def _unavailable(key: str, reason: str, flags: tuple[str, ...] = ()) -> CriterionDraft:
    return CriterionDraft(
        key=key,
        status="unavailable",
        score=None,
        feedback=None,
        reason_code=reason,
        flags=flags,
        needs_mentor_attention=True,
    )


def validate_grade_draft(
    task_input: GradeDraftInputV1, response: GradeDraftV1
) -> DraftValidation:
    """Validate model output against marking criteria and the exact supplied evidence.

    A failed or errored check is surfaced as a flag requiring mentor attention. The score cap for
    failed checks is intentionally not guessed here; its fraction remains open in guide question
    Q25. The whole-number rule is likewise pending that answer.
    """
    expected = [criterion.key for criterion in task_input.criteria]
    returned = [criterion.key for criterion in response.criteria]
    if not expected:
        return DraftValidation((), None)
    if len(expected) != len(set(expected)) or len(returned) != len(set(returned)):
        return DraftValidation(
            tuple(_unavailable(key, "criterion_set_invalid") for key in expected), None
        )
    if set(expected) != set(returned):
        return DraftValidation(
            tuple(_unavailable(key, "criterion_set_mismatch") for key in expected), None
        )

    check_text = {
        criterion.key: {check.check_id: check.evidence for check in criterion.checks}
        for criterion in task_input.criteria
    }
    excerpt_text = {
        criterion.key: {
            excerpt.excerpt_id: excerpt.text for excerpt in criterion.excerpts
        }
        for criterion in task_input.criteria
    }
    duplicate_excerpt_ids = {
        criterion.key
        for criterion in task_input.criteria
        if len({excerpt.excerpt_id for excerpt in criterion.excerpts})
        != len(criterion.excerpts)
    }
    duplicate_check_ids = {
        criterion.key
        for criterion in task_input.criteria
        if len({check.check_id for check in criterion.checks}) != len(criterion.checks)
    }
    check_by_criterion = {
        criterion.key: criterion.checks for criterion in task_input.criteria
    }
    points_by_criterion = {
        criterion.key: criterion.points_max for criterion in task_input.criteria
    }
    response_by_key = {criterion.key: criterion for criterion in response.criteria}

    results: list[CriterionDraft] = []
    for key in expected:
        item = response_by_key[key]
        if key in duplicate_excerpt_ids or key in duplicate_check_ids:
            results.append(_unavailable(key, "evidence_set_invalid"))
            continue
        score = item.score
        if isinstance(score, bool) or score < 0 or score > points_by_criterion[key]:
            results.append(_unavailable(key, "score_out_of_range"))
            continue

        evidence_ok = True
        for evidence in item.evidence:
            source_text = (
                check_text[key].get(evidence.id)
                if evidence.kind == "check"
                else excerpt_text[key].get(evidence.id)
            )
            if source_text is None or (
                evidence.quote is not None
                and (not evidence.quote.strip() or evidence.quote not in source_text)
            ):
                evidence_ok = False
                break
        if not evidence_ok:
            results.append(_unavailable(key, "evidence_not_found"))
            continue

        check_results = {check.result for check in check_by_criterion[key]}
        flags = tuple(
            flag
            for result, flag in (("fail", "check_failed"), ("error", "check_error"))
            if result in check_results
        )
        if "fail" in check_results and score == points_by_criterion[key]:
            results.append(
                _unavailable(key, "failed_check_full_score", ("check_failed",))
            )
            continue
        results.append(
            CriterionDraft(
                key=key,
                status="ok",
                score=score,
                feedback=item.feedback,
                reason_code=None,
                flags=flags,
                needs_mentor_attention=item.needs_mentor_attention or bool(flags),
            )
        )

    total = (
        sum(result.score or 0 for result in results)
        if all(result.status == "ok" for result in results)
        else None
    )
    return DraftValidation(tuple(results), total)

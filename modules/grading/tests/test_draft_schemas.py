"""Private grade_draft schemas and code-side validation (design §4.3(d), §9.5)."""

from __future__ import annotations

from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from grading.draft_schemas import (
    GRADE_DRAFT_INPUT_V1_SCHEMA,
    GRADE_DRAFT_OUTPUT_V1_SCHEMA,
    GradeDraftInputV1,
    GradeDraftV1,
)
from grading.draft_validation import validate_grade_draft
from grading.messages import DRAFT_REASON_TEXT


def check_input(
    *, check_id: str = "check-1", result: str = "pass", evidence: str = "check passed"
) -> dict[str, Any]:
    return {
        "check_id": check_id,
        "name": "readme_sections",
        "arg": "Setup",
        "result": result,
        "evidence": evidence,
    }


def criterion_input(
    key: str = "readme",
    *,
    points: int = 5,
    checks: list[dict[str, Any]] | None = None,
    excerpts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "name": "README",
        "points_max": points,
        "full_marks_when": "The README has a Setup section.",
        "judgement_only": False,
        "checks": [check_input()] if checks is None else checks,
        "excerpts": excerpts or [],
    }


def task_input(*criteria: dict[str, Any]) -> GradeDraftInputV1:
    return GradeDraftInputV1.model_validate(
        {"assignment_idnumber": "wk-02-task", "criteria": list(criteria)}
    )


def criterion_output(
    key: str = "readme",
    *,
    score: float = 4.0,
    evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "score": score,
        "evidence": (
            [{"kind": "check", "id": "check-1"}] if evidence is None else evidence
        ),
        "feedback": "The Setup section is present.",
        "needs_mentor_attention": False,
    }


def response(*criteria: dict[str, Any]) -> GradeDraftV1:
    return GradeDraftV1.model_validate({"criteria": list(criteria)})


def test_generated_schemas_are_valid_closed_json_schemas() -> None:
    Draft202012Validator.check_schema(GRADE_DRAFT_INPUT_V1_SCHEMA)
    Draft202012Validator.check_schema(GRADE_DRAFT_OUTPUT_V1_SCHEMA)

    assert GRADE_DRAFT_INPUT_V1_SCHEMA["additionalProperties"] is False
    assert GRADE_DRAFT_OUTPUT_V1_SCHEMA["additionalProperties"] is False
    assert "total" not in GRADE_DRAFT_OUTPUT_V1_SCHEMA["properties"]


def test_unavailable_draft_reasons_have_safe_user_facing_text() -> None:
    expected = {
        "criterion_set_invalid",
        "criterion_set_mismatch",
        "score_out_of_range",
        "evidence_set_invalid",
        "evidence_not_found",
        "failed_check_full_score",
    }

    assert set(DRAFT_REASON_TEXT) == expected
    assert all(
        "{" not in message and "}" not in message
        for message in DRAFT_REASON_TEXT.values()
    )


def test_input_schema_rejects_identity_and_unknown_fields() -> None:
    payload = {
        "assignment_idnumber": "wk-02-task",
        "learner_name": "not sent to the model",
        "criteria": [criterion_input()],
    }

    with pytest.raises(ValidationError):
        GradeDraftInputV1.model_validate(payload)


def test_output_schema_requires_evidence_and_rejects_a_total() -> None:
    empty_evidence = {"criteria": [criterion_output(evidence=[])]}
    model_total = {"criteria": [criterion_output()], "total": 4}

    with pytest.raises(ValidationError):
        GradeDraftV1.model_validate(empty_evidence)
    with pytest.raises(ValidationError):
        GradeDraftV1.model_validate(model_total)


def test_validation_matches_criteria_by_key_and_computes_total_in_code() -> None:
    output = response(
        criterion_output(
            "report", score=6.0, evidence=[{"kind": "excerpt", "id": "e1"}]
        ),
        criterion_output("readme", score=4.0),
    )
    # Build an input with an excerpt for the report criterion.
    source = task_input(
        criterion_input("readme", points=5),
        criterion_input(
            "report",
            points=10,
            checks=[],
            excerpts=[
                {"excerpt_id": "e1", "source": "report", "text": "A useful report."}
            ],
        ),
    )

    result = validate_grade_draft(source, output)

    assert [(item.key, item.score) for item in result.criteria] == [
        ("readme", 4.0),
        ("report", 6.0),
    ]
    assert result.total == 10.0


def test_mismatched_or_duplicate_criteria_are_unavailable() -> None:
    source = task_input(criterion_input())

    mismatch = validate_grade_draft(source, response(criterion_output("other")))
    duplicate = validate_grade_draft(
        source, response(criterion_output(), criterion_output())
    )

    assert mismatch.criteria[0].reason_code == "criterion_set_mismatch"
    assert duplicate.criteria[0].reason_code == "criterion_set_invalid"
    assert mismatch.total is None and duplicate.total is None


def test_empty_criteria_never_produces_a_zero_grade() -> None:
    result = validate_grade_draft(task_input(), response())

    assert result.criteria == ()
    assert result.total is None


def test_score_above_marking_table_maximum_is_unavailable() -> None:
    result = validate_grade_draft(
        task_input(criterion_input(points=5)), response(criterion_output(score=5.5))
    )

    assert result.criteria[0].status == "unavailable"
    assert result.criteria[0].reason_code == "score_out_of_range"
    assert result.total is None


def test_check_evidence_must_belong_to_the_matching_criterion() -> None:
    source = task_input(
        criterion_input("first", checks=[check_input(check_id="check-1")]),
        criterion_input("second", checks=[check_input(check_id="check-2")]),
    )
    output = response(
        criterion_output("first", evidence=[{"kind": "check", "id": "check-1"}]),
        criterion_output("second", evidence=[{"kind": "check", "id": "check-1"}]),
    )

    result = validate_grade_draft(source, output)

    assert result.criteria[0].status == "ok"
    assert result.criteria[1].reason_code == "evidence_not_found"
    assert result.total is None


def test_evidence_quotes_must_be_exact_substrings() -> None:
    source = task_input(
        criterion_input(
            checks=[],
            excerpts=[
                {"excerpt_id": "e1", "source": "report", "text": "Two choices work."}
            ],
        )
    )
    exact = response(
        criterion_output(
            evidence=[{"kind": "excerpt", "id": "e1", "quote": "choices work"}]
        )
    )
    invented = response(
        criterion_output(
            evidence=[{"kind": "excerpt", "id": "e1", "quote": "all tests pass"}]
        )
    )

    assert validate_grade_draft(source, exact).criteria[0].status == "ok"
    assert (
        validate_grade_draft(source, invented).criteria[0].reason_code
        == "evidence_not_found"
    )


def test_excerpt_evidence_is_scoped_to_its_own_criterion() -> None:
    source = task_input(
        criterion_input(
            "first",
            checks=[],
            excerpts=[{"excerpt_id": "shared", "source": "readme", "text": "alpha"}],
        ),
        criterion_input(
            "second",
            checks=[],
            excerpts=[{"excerpt_id": "shared", "source": "report", "text": "beta"}],
        ),
    )
    output = response(
        criterion_output(
            "first",
            evidence=[{"kind": "excerpt", "id": "shared", "quote": "beta"}],
        ),
        criterion_output(
            "second",
            evidence=[{"kind": "excerpt", "id": "shared", "quote": "beta"}],
        ),
    )

    result = validate_grade_draft(source, output)

    assert result.criteria[0].reason_code == "evidence_not_found"
    assert result.criteria[1].status == "ok"
    assert result.total is None


def test_duplicate_excerpt_ids_within_a_criterion_are_refused() -> None:
    source = task_input(
        criterion_input(
            checks=[],
            excerpts=[
                {"excerpt_id": "same", "source": "readme", "text": "alpha"},
                {"excerpt_id": "same", "source": "report", "text": "beta"},
            ],
        )
    )
    output = response(
        criterion_output(evidence=[{"kind": "excerpt", "id": "same", "quote": "alpha"}])
    )

    result = validate_grade_draft(source, output)

    assert result.criteria[0].reason_code == "evidence_set_invalid"
    assert result.total is None


def test_duplicate_check_ids_within_a_criterion_are_refused() -> None:
    source = task_input(
        criterion_input(
            checks=[
                check_input(check_id="same", evidence="first"),
                check_input(check_id="same", evidence="second"),
            ]
        )
    )
    output = response(criterion_output(evidence=[{"kind": "check", "id": "same"}]))

    result = validate_grade_draft(source, output)

    assert result.criteria[0].status == "unavailable"
    assert result.criteria[0].reason_code == "evidence_set_invalid"
    assert result.total is None


@pytest.mark.parametrize("quote", ["", "   ", "\n\t"])
def test_empty_or_whitespace_quotes_are_refused(quote: str) -> None:
    source = task_input(
        criterion_input(
            checks=[],
            excerpts=[{"excerpt_id": "e1", "source": "report", "text": "Any content."}],
        )
    )
    output = response(
        criterion_output(evidence=[{"kind": "excerpt", "id": "e1", "quote": quote}])
    )

    result = validate_grade_draft(source, output)

    assert result.criteria[0].reason_code == "evidence_not_found"
    assert result.total is None


def test_failed_check_forbids_full_marks_but_flags_a_partial_score() -> None:
    source = task_input(criterion_input(checks=[check_input(result="fail")]))

    full = validate_grade_draft(source, response(criterion_output(score=5.0)))
    partial = validate_grade_draft(source, response(criterion_output(score=4.0)))

    assert full.criteria[0].reason_code == "failed_check_full_score"
    assert full.criteria[0].flags == ("check_failed",)
    assert full.total is None
    assert partial.criteria[0].status == "ok"
    assert partial.criteria[0].flags == ("check_failed",)
    assert partial.criteria[0].needs_mentor_attention
    assert partial.total == 4.0


def test_check_error_is_a_mentor_attention_flag() -> None:
    source = task_input(criterion_input(checks=[check_input(result="error")]))

    result = validate_grade_draft(source, response(criterion_output(score=3.0)))

    assert result.criteria[0].status == "ok"
    assert result.criteria[0].flags == ("check_error",)
    assert result.criteria[0].needs_mentor_attention

"""Private, versioned schemas for the grading module's ``grade_draft`` task.

These schemas contain only criterion data, check evidence, and capped excerpts. They deliberately
exclude learner identity, Moodle IDs, and any aggregate grade; the total is computed by code.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class GradeDraftCheckInput(_StrictModel):
    check_id: StrictStr
    name: StrictStr
    arg: StrictStr | None
    result: Literal["pass", "fail", "error"]
    evidence: StrictStr


class GradeDraftExcerptInput(_StrictModel):
    excerpt_id: StrictStr
    source: Literal["readme", "report"]
    text: StrictStr


class GradeDraftCriterionInput(_StrictModel):
    key: StrictStr
    name: StrictStr
    points_max: int = Field(ge=0)
    full_marks_when: StrictStr
    judgement_only: StrictBool
    checks: list[GradeDraftCheckInput]
    excerpts: list[GradeDraftExcerptInput]


class GradeDraftInputV1(_StrictModel):
    """The complete, identity-free input for one submission's single model call."""

    assignment_idnumber: StrictStr
    criteria: list[GradeDraftCriterionInput]


class GradeDraftEvidenceV1(_StrictModel):
    kind: Literal["check", "excerpt"]
    id: StrictStr
    quote: StrictStr | None = None


class GradeDraftCriterionV1(_StrictModel):
    key: StrictStr
    score: float = Field(ge=0)
    evidence: list[GradeDraftEvidenceV1] = Field(min_length=1)
    feedback: StrictStr
    needs_mentor_attention: StrictBool


class GradeDraftV1(_StrictModel):
    """Structured model output; no total is accepted from the model."""

    criteria: list[GradeDraftCriterionV1]


GRADE_DRAFT_INPUT_V1_SCHEMA = GradeDraftInputV1.model_json_schema()
GRADE_DRAFT_OUTPUT_V1_SCHEMA = GradeDraftV1.model_json_schema()

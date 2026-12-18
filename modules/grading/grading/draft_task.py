"""The grading module's registered B5 task and one-call draft orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import model_interface as model
from pydantic import ValidationError

from .draft_schemas import (
    GRADE_DRAFT_INPUT_V1_SCHEMA,
    GRADE_DRAFT_OUTPUT_V1_SCHEMA,
    GradeDraftInputV1,
    GradeDraftV1,
)
from .draft_validation import DraftValidation, validate_grade_draft

TASK_NAME = "grade_draft"
PROMPT_DIR = Path(__file__).resolve().parent / "prompts" / TASK_NAME


class DraftOutputInvalid(Exception):
    """The B5-validated value could not be read by the private Pydantic model."""


@dataclass(frozen=True)
class GradeDraftRun:
    validation: DraftValidation
    prompt_version: str
    meta: dict[str, Any]
    # The validated model output: the evidence of each usable criterion is stored with its draft.
    response: GradeDraftV1 | None = None


def task_spec() -> model.TaskSpec:
    """Register the task once, using module-owned prompts and generated schemas."""
    try:
        existing = model.get_task(TASK_NAME)
    except model.UnregisteredTask:
        return model.register_task(
            TASK_NAME,
            GRADE_DRAFT_INPUT_V1_SCHEMA,
            GRADE_DRAFT_OUTPUT_V1_SCHEMA,
            prompt_dir=PROMPT_DIR,
        )
    if (
        existing.input_schema != GRADE_DRAFT_INPUT_V1_SCHEMA
        or existing.output_schema != GRADE_DRAFT_OUTPUT_V1_SCHEMA
    ):
        raise model.SchemaMismatch(
            "The registered grade_draft task does not match the grading module schemas."
        )
    return existing


def run_grade_draft(task_input: GradeDraftInputV1) -> GradeDraftRun:
    """Make one model.run call for a submission version and validate its result in code.

    The B5 runner owns its single retry for structurally invalid JSON. This function does not
    retry model calls for grading-rule or evidence failures.
    """
    if not isinstance(task_input, GradeDraftInputV1):
        raise TypeError("task_input must be a GradeDraftInputV1")
    spec = task_spec()
    result = model.run(
        task=TASK_NAME,
        inputs=task_input.model_dump(mode="json"),
        output_schema=spec.output_schema,
    )
    try:
        response = GradeDraftV1.model_validate(result.data)
    except ValidationError:
        # Do not surface model output or Pydantic's input-bearing validation details.
        raise DraftOutputInvalid("The grade_draft result could not be read.") from None
    return GradeDraftRun(
        validation=validate_grade_draft(task_input, response),
        prompt_version=str(result.meta["prompt_version"]),
        meta=dict(result.meta),
        response=response,
    )

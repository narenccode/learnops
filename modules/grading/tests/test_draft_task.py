"""Task registration and the one-call grading draft orchestration."""

from __future__ import annotations

import uuid

from types import SimpleNamespace
from typing import Any

import pytest

from grading import draft_task
from grading.draft_schemas import GradeDraftInputV1

CALL_ID = uuid.UUID("00000000-0000-4000-8000-0000000000c1")


@pytest.fixture(autouse=True)
def isolated_task_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = draft_task.model.TaskRegistry()
    monkeypatch.setattr(draft_task.model, "get_task", registry.get)
    monkeypatch.setattr(draft_task.model, "register_task", registry.register)


def input_data() -> GradeDraftInputV1:
    return GradeDraftInputV1.model_validate(
        {
            "assignment_idnumber": "wk-02-task",
            "criteria": [
                {
                    "key": "readme",
                    "name": "README",
                    "points_max": 5,
                    "full_marks_when": "The README has a Setup section.",
                    "judgement_only": False,
                    "checks": [
                        {
                            "check_id": "check-1",
                            "name": "readme_sections",
                            "arg": "Setup",
                            "result": "pass",
                            "evidence": "Setup section found",
                        }
                    ],
                    "excerpts": [],
                }
            ],
        }
    )


def test_task_registration_uses_module_schemas_and_versioned_prompt() -> None:
    spec = draft_task.task_spec()

    assert spec.name == "grade_draft"
    assert spec.input_schema == draft_task.GRADE_DRAFT_INPUT_V1_SCHEMA
    assert spec.output_schema == draft_task.GRADE_DRAFT_OUTPUT_V1_SCHEMA
    assert spec.prompt.prompt_version == "grade_draft/v1"
    assert draft_task.task_spec() is spec


def test_task_spec_refuses_a_different_registered_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = draft_task.model.TaskRegistry()
    registry.register(
        draft_task.TASK_NAME,
        {"type": "object"},
        {"type": "object"},
        prompt_dir=draft_task.PROMPT_DIR,
    )
    monkeypatch.setattr(draft_task.model, "get_task", registry.get)

    with pytest.raises(draft_task.model.SchemaMismatch):
        draft_task.task_spec()


def test_run_grade_draft_rejects_the_wrong_input_type() -> None:
    with pytest.raises(TypeError, match="GradeDraftInputV1"):
        draft_task.run_grade_draft({})  # type: ignore[arg-type]


def test_run_grade_draft_makes_one_call_and_validates_in_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = input_data()
    calls: list[tuple[str, dict[str, Any], object]] = []

    def fake_run(*, task: str, inputs: dict[str, Any], output_schema: object) -> object:
        calls.append((task, inputs, output_schema))
        return SimpleNamespace(
            data={
                "criteria": [
                    {
                        "key": "readme",
                        "score": 4,
                        "evidence": [{"kind": "check", "id": "check-1"}],
                        "feedback": "The Setup section is present.",
                        "needs_mentor_attention": False,
                    }
                ]
            },
            meta={"prompt_version": "grade_draft/v1", "provider": "fake"},
            call_id=CALL_ID,
        )

    monkeypatch.setattr(draft_task.model, "run", fake_run)
    result = draft_task.run_grade_draft(source)

    assert len(calls) == 1
    assert calls[0][0] == "grade_draft"
    assert calls[0][1] == source.model_dump(mode="json")
    assert calls[0][2] == draft_task.task_spec().output_schema
    assert result.validation.total == 4
    assert result.prompt_version == "grade_draft/v1"
    assert result.meta["provider"] == "fake"
    assert result.call_id == CALL_ID  # the call's own row, for draft_set.model_call_id


def test_unreadable_model_output_does_not_expose_model_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        draft_task.model,
        "run",
        lambda **_kwargs: SimpleNamespace(
            data={"private learner text": "do not expose"},
            meta={"prompt_version": "grade_draft/v1"},
            call_id=CALL_ID,
        ),
    )

    with pytest.raises(draft_task.DraftOutputInvalid) as error:
        draft_task.run_grade_draft(input_data())

    assert "private learner text" not in str(error.value)
    assert "do not expose" not in str(error.value)
    assert (
        error.value.call_id == CALL_ID
    )  # the call was logged; only its value was unreadable

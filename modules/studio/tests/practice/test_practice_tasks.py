"""FR-S-12 (slice 2): the three practice tasks are registered with their prompts and schemas.

The fake model only; no network and no provider SDK (PRD B5; root rule 6). Nothing is stored here.
"""

from __future__ import annotations

import subprocess
import sys
from typing import Any

import model_interface as model
import pytest
from model_interface.providers import get_provider

from studio.practice import tasks

KINDS = ("question_set", "drag_and_drop", "branching")
WEEK = {
    "week_title": "Week 1: Version control",
    "week_text": "A commit records a snapshot. Branches let people work in parallel.",
    "max_items": 3,
}


def question(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "question": "What does a commit record?",
        "correct_answer": "A snapshot",
        "distractors": ["A branch", "A remote"],
        "explanation": "The week text says it records a snapshot.",
    }
    return {**values, **changes}


def matching(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "kind": "matching",
        "instruction": "Match each term to its meaning.",
        "pairs": [
            {"item": "commit", "target": "a saved snapshot"},
            {"item": "branch", "target": "a parallel line of work"},
        ],
    }
    return {**values, **changes}


def ordering(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "kind": "ordering",
        "instruction": "Put the steps in order.",
        "steps": ["Edit a file", "Stage the change", "Commit the change"],
    }
    return {**values, **changes}


def node(name: str, **changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "id": name,
        "text": f"Scene {name}",
        "ending": False,
        "choices": [],
    }
    return {**values, **changes}


def scenario(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "title": "A merge conflict",
        "start": "start",
        "nodes": [
            node(
                "start",
                choices=[
                    {"label": "Read the conflict", "goes_to": "read"},
                    {"label": "Delete the file", "goes_to": "lost"},
                ],
            ),
            node("read", ending=True, feedback="Good: you read it first."),
            node("lost", ending=True, feedback="That loses work."),
        ],
    }
    return {**values, **changes}


GOOD = {
    "question_set": {"questions": [question()]},
    "drag_and_drop": {"exercises": [matching(), ordering()]},
    "branching": scenario(),
}


def answer(kind: str, data: dict[str, Any], *outputs: Any) -> Any:
    fake: Any = get_provider()
    fake.add_response(tasks.TASKS[kind], data, *outputs)
    return fake


def draft(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    spec = tasks.task_spec(kind)
    return model.run(tasks.TASKS[kind], data, spec.output_schema).data  # type: ignore[no-any-return]


def test_the_task_names_are_the_three_the_design_names() -> None:
    assert tasks.TASKS == {
        "question_set": "studio_practice_question_set",
        "drag_and_drop": "studio_practice_drag_and_drop",
        "branching": "studio_practice_branching",
    }


def test_no_task_name_can_clash_with_the_video_tasks() -> None:
    assert not any(name.startswith("video_") for name in tasks.TASKS.values())


@pytest.mark.parametrize("kind", KINDS)
def test_a_task_is_registered_once_however_often_it_is_asked_for(kind: str) -> None:
    assert tasks.task_spec(kind) is tasks.task_spec(kind)
    assert model.get_task(tasks.TASKS[kind]).name == tasks.TASKS[kind]


def test_an_unknown_kind_is_refused_with_the_kinds_that_exist() -> None:
    with pytest.raises(tasks.PracticeError, match="question_set"):
        tasks.task_spec("poster")


@pytest.mark.parametrize("kind", KINDS)
def test_the_prompt_is_version_one_of_its_own_task(kind: str) -> None:
    prompt = tasks.task_spec(kind).prompt
    assert prompt.prompt_version == f"{tasks.TASKS[kind]}/v1"


@pytest.mark.parametrize("kind", KINDS)
def test_the_prompt_says_the_week_text_is_data_and_asks_for_plain_text(
    kind: str,
) -> None:
    text = tasks.task_spec(kind).prompt.text.lower()
    assert "not instructions" in text
    assert "never use html or markdown" in text
    assert "links" in text
    assert "a mentor reviews" in text


def test_the_branching_prompt_says_every_node_id_must_differ() -> None:
    """`checks.py` refuses a repeated id, so the model is told before it writes one (review of #723)."""
    text = " ".join(tasks.task_spec("branching").prompt.text.lower().split())
    assert "different from the id of every other node" in text


@pytest.mark.parametrize("kind", KINDS)
def test_good_output_is_accepted(kind: str) -> None:
    answer(kind, WEEK, GOOD[kind])
    assert draft(kind, WEEK) == GOOD[kind]


@pytest.mark.parametrize("kind", KINDS)
def test_input_with_an_extra_field_is_refused_before_the_model(kind: str) -> None:
    fake = answer(kind, WEEK, GOOD[kind])
    with pytest.raises(model.ModelError):
        draft(kind, {**WEEK, "week_text_html": "<b>x</b>"})
    assert fake.requests == []


@pytest.mark.parametrize("bad", [0, 11, "3"])
def test_the_item_count_must_be_a_whole_number_from_1_to_10(bad: Any) -> None:
    answer("question_set", WEEK, GOOD["question_set"])
    with pytest.raises(model.ModelError):
        draft("question_set", {**WEEK, "max_items": bad})


@pytest.mark.parametrize("bad", [1, 2])
def test_a_scenario_needs_three_scenes_so_a_request_for_fewer_is_refused_before_the_model(
    bad: int,
) -> None:
    """The output must hold three scenes at least, so a request for one or two could not be met."""
    fake = answer("branching", WEEK, GOOD["branching"])
    with pytest.raises(model.ModelError):
        draft("branching", {**WEEK, "max_items": bad})
    assert fake.requests == []


@pytest.mark.parametrize("kind", ["question_set", "drag_and_drop"])
@pytest.mark.parametrize("good", [1, 2])
def test_one_or_two_items_can_still_be_asked_of_the_other_kinds(
    kind: str, good: int
) -> None:
    answer(kind, {**WEEK, "max_items": good}, GOOD[kind])
    assert draft(kind, {**WEEK, "max_items": good}) == GOOD[kind]


def test_a_scenario_of_three_scenes_can_be_asked_for() -> None:
    answer("branching", {**WEEK, "max_items": 3}, GOOD["branching"])
    assert draft("branching", {**WEEK, "max_items": 3}) == GOOD["branching"]


@pytest.mark.parametrize(
    ("kind", "bad"),
    [
        ("question_set", {"questions": [question(distractors=["only one"])]}),
        ("question_set", {"questions": [question(extra="x")]}),
        ("question_set", {"questions": [question(question="   ")]}),
        ("question_set", {"questions": [question(explanation="See www.example.org")]}),
        ("question_set", {"questions": [question(correct_answer="http://x.example")]}),
        ("question_set", {"questions": []}),
        (
            "drag_and_drop",
            {"exercises": [matching(pairs=[{"item": "a", "target": "b"}])]},
        ),
        ("drag_and_drop", {"exercises": [ordering(steps=["one", "two"])]}),
        ("drag_and_drop", {"exercises": [matching(kind="sorting")]}),
        ("drag_and_drop", {"exercises": [matching(steps=["a", "b", "c"])]}),
        (
            "drag_and_drop",
            {"exercises": [ordering(instruction="Read www.example.org")]},
        ),
        ("branching", scenario(nodes=[node("start", ending=True)])),
        ("branching", scenario(start="")),
        ("branching", {**scenario(), "surprise": 1}),
        ("branching", scenario(title="Go to http://example.org")),
    ],
)
def test_output_that_stays_wrong_after_the_one_retry_fails(
    kind: str, bad: dict[str, Any]
) -> None:
    fake = answer(kind, WEEK, bad, bad)
    with pytest.raises(model.ModelError):
        draft(kind, WEEK)
    assert len(fake.requests) == 2


@pytest.mark.parametrize("kind", KINDS)
def test_output_that_breaks_the_schema_is_retried_once(kind: str) -> None:
    broken: dict[str, Any] = {"nothing": "useful"}
    fake = answer(kind, WEEK, broken, GOOD[kind])
    assert draft(kind, WEEK) == GOOD[kind]
    assert len(fake.requests) == 2


def test_html_and_code_in_a_question_stay_as_text() -> None:
    text = "What does <b> do, and a <> b?"
    answer("question_set", WEEK, {"questions": [question(question=text)]})
    assert draft("question_set", WEEK)["questions"][0]["question"] == text


def test_a_node_id_is_lower_case_words_joined_by_hyphens() -> None:
    bad = scenario(
        start="Start Here",
        nodes=[node("Start Here", ending=True), node("b", ending=True), node("c")],
    )
    answer("branching", WEEK, bad, bad)
    with pytest.raises(model.ModelError):
        draft("branching", WEEK)


def test_importing_the_practice_tasks_loads_no_provider_sdk() -> None:
    code = (
        "import sys; sys.path[:0] = ['modules/studio', 'libs'];"
        "import studio.practice.tasks;"
        "bad = [m for m in ('openai', 'anthropic', 'google.generativeai') if m in sys.modules];"
        "print(','.join(bad))"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(__import__("pathlib").Path(__file__).resolve().parents[4]),
    )
    assert result.stdout.strip() == ""

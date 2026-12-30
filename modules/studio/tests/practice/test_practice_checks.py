"""FR-S-12 (slice 2): the checks a schema cannot make (repeated answers, a broken branching graph).

Pure functions on plain data; no model, no database. Messages name an item by its number and never
quote the model's text (design 15.7).
"""

from __future__ import annotations

from typing import Any

import pytest

from studio.practice import checks, tasks

from test_practice_tasks import matching, node, ordering, question, scenario

ASKED = 10  # the most items a request can ask for; these tests are about other problems


def refuses(kind: str, output: dict[str, Any], *words: str) -> None:
    with pytest.raises(tasks.PracticeError) as refused:
        checks.check(kind, output, ASKED)
    for word in words:
        assert word in str(refused.value)


def test_good_output_of_every_kind_passes() -> None:
    checks.check("question_set", {"questions": [question()]}, ASKED)
    checks.check("drag_and_drop", {"exercises": [matching(), ordering()]}, ASKED)
    checks.check("branching", scenario(), ASKED)


def test_every_task_has_a_check_and_the_other_way_round() -> None:
    assert set(checks._CHECKS) == set(tasks.TASKS)


def test_an_unknown_kind_is_refused() -> None:
    with pytest.raises(tasks.PracticeError, match="question_set"):
        checks.check("poster", {}, ASKED)


@pytest.mark.parametrize(
    "bad",
    [
        question(distractors=["A snapshot", "A remote"]),
        question(distractors=["a SNAPSHOT ", "A remote"]),
        question(distractors=["A branch", "a branch"]),
    ],
)
def test_a_question_whose_answers_repeat_is_refused_by_number(
    bad: dict[str, Any],
) -> None:
    refuses("question_set", {"questions": [question(), bad]}, "question 2")


def test_a_message_never_quotes_the_models_text() -> None:
    odd_words = "PRIVATE-WEEK-WORDS"
    bad = question(correct_answer=odd_words, distractors=[odd_words, "other"])
    with pytest.raises(tasks.PracticeError) as refused:
        checks.check("question_set", {"questions": [bad]}, ASKED)
    assert odd_words not in str(refused.value)


def test_matching_with_a_repeated_item_or_target_is_refused() -> None:
    twice_item = matching(
        pairs=[{"item": "a", "target": "x"}, {"item": "A", "target": "y"}]
    )
    twice_target = matching(
        pairs=[{"item": "a", "target": "x"}, {"item": "b", "target": " X"}]
    )
    refuses("drag_and_drop", {"exercises": [twice_item]}, "exercise 1")
    refuses("drag_and_drop", {"exercises": [matching(), twice_target]}, "exercise 2")


def test_ordering_with_a_repeated_step_is_refused() -> None:
    refuses(
        "drag_and_drop",
        {"exercises": [ordering(steps=["a", "b", "A"])]},
        "exercise 1",
    )


def test_a_choice_to_a_node_that_does_not_exist_is_refused() -> None:
    bad = scenario()
    bad["nodes"][0]["choices"][0]["goes_to"] = "nowhere"
    refuses("branching", bad, "node 1", "does not exist")


def test_a_start_that_is_not_a_node_is_refused() -> None:
    refuses("branching", scenario(start="nowhere"), "start")


def test_two_nodes_with_the_same_id_are_refused() -> None:
    bad = scenario()
    bad["nodes"][2]["id"] = "read"
    refuses("branching", bad, "node 3", "same id")


def test_an_ending_with_choices_is_refused() -> None:
    bad = scenario()
    bad["nodes"][1]["choices"] = [{"label": "Go on", "goes_to": "lost"}]
    refuses("branching", bad, "node 2", "ending")


def test_a_node_that_is_not_an_ending_needs_two_or_more_choices() -> None:
    bad = scenario()
    bad["nodes"][0]["choices"] = [{"label": "Read the conflict", "goes_to": "read"}]
    refuses("branching", bad, "node 1", "at least two")


def test_a_scenario_with_no_reachable_ending_is_refused() -> None:
    loop = scenario(
        nodes=[
            node(
                "start",
                choices=[
                    {"label": "On", "goes_to": "b"},
                    {"label": "Again", "goes_to": "start"},
                ],
            ),
            node(
                "b",
                choices=[
                    {"label": "Back", "goes_to": "start"},
                    {"label": "Stay", "goes_to": "b"},
                ],
            ),
            node("c", ending=True),
        ]
    )
    refuses("branching", loop, "no ending")


def test_a_node_nobody_can_reach_is_refused_by_number() -> None:
    bad = scenario()
    bad["nodes"].append(node("island", ending=True))
    refuses("branching", bad, "node 4", "cannot be reached")


def test_a_loop_back_is_allowed_while_an_ending_can_still_be_reached() -> None:
    ok = scenario(
        nodes=[
            node(
                "start",
                choices=[
                    {"label": "Try again", "goes_to": "start"},
                    {"label": "Finish", "goes_to": "end"},
                ],
            ),
            node("end", ending=True),
        ]
    )
    checks.check("branching", ok, ASKED)


# --- the number of items asked for (the review of #723) -----------------------------------------


def four_questions() -> dict[str, Any]:
    return {"questions": [question() for _ in range(4)]}


def three_exercises() -> dict[str, Any]:
    return {"exercises": [matching(), ordering(), matching()]}


def five_scenes() -> dict[str, Any]:
    """Five scenes that can all be reached, so only their number is wrong."""
    nodes = [
        node(
            "start",
            choices=[
                {"label": "Left", "goes_to": "a"},
                {"label": "Right", "goes_to": "b"},
            ],
        ),
        node(
            "a",
            choices=[
                {"label": "On", "goes_to": "c"},
                {"label": "Stop", "goes_to": "b"},
            ],
        ),
        node("b", ending=True),
        node("c", ending=True),
        node("d", ending=True),
    ]
    nodes[1]["choices"][1]["goes_to"] = "d"
    return scenario(nodes=nodes)


@pytest.mark.parametrize(
    ("kind", "output", "asked", "words"),
    [
        ("question_set", four_questions(), 3, ("4 questions", "3")),
        ("drag_and_drop", three_exercises(), 2, ("3 exercises", "2")),
        ("branching", five_scenes(), 4, ("5 scenes", "4")),
    ],
)
def test_more_items_than_were_asked_for_are_refused_with_both_numbers(
    kind: str, output: dict[str, Any], asked: int, words: tuple[str, ...]
) -> None:
    with pytest.raises(tasks.PracticeError) as refused:
        checks.check(kind, output, asked)
    for word in words:
        assert word in str(refused.value)


@pytest.mark.parametrize(
    ("kind", "output", "asked"),
    [
        ("question_set", four_questions(), 4),
        ("drag_and_drop", three_exercises(), 3),
        ("branching", five_scenes(), 5),
        ("question_set", four_questions(), 10),
    ],
)
def test_as_many_items_as_were_asked_for_or_fewer_are_accepted(
    kind: str, output: dict[str, Any], asked: int
) -> None:
    checks.check(kind, output, asked)


def test_the_count_is_checked_before_the_items_are_read() -> None:
    """A draft that is too long and also has a repeated answer says how long it is first."""
    bad = {"questions": [question(distractors=["A snapshot", "A remote"])] * 4}
    with pytest.raises(tasks.PracticeError, match="4 questions"):
        checks.check("question_set", bad, 3)

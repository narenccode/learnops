"""FR-S-12 (slice 3): a model answer becomes a card of items a mentor keeps or drops (design 15.4).

No database and no model: the answers are written out here. The card is Studio's own private format
(B7 defines none), so these tests are its definition.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from studio import messages
from studio.practice import card, tasks

from test_practice_tasks import matching, ordering, question, scenario


def three_questions() -> dict[str, Any]:
    return {"questions": [question(question=f"Question {n}?") for n in (1, 2, 3)]}


# --- from a model answer to a card -------------------------------------------------------------


def test_a_question_set_gives_one_pending_item_per_question() -> None:
    answer = three_questions()
    items = card.card_from_output("question_set", answer, 3)
    assert [item["id"] for item in items] == ["i1", "i2", "i3"]
    assert {item["state"] for item in items} == {"pending"}
    assert [item["content"] for item in items] == answer["questions"]


def test_drag_and_drop_gives_one_item_per_exercise() -> None:
    answer = {"exercises": [matching(), ordering()]}
    items = card.card_from_output("drag_and_drop", answer, 2)
    assert [item["content"] for item in items] == answer["exercises"]


def test_a_scenario_is_one_item_because_it_is_kept_or_dropped_whole() -> None:
    answer = scenario()
    items = card.card_from_output("branching", answer, 5)
    assert len(items) == 1
    assert items[0]["content"] == answer


def test_the_card_is_a_copy_so_a_later_change_to_the_answer_does_not_reach_it() -> None:
    answer = three_questions()
    items = card.card_from_output("question_set", answer, 3)
    answer["questions"][0]["question"] = "changed"
    assert items[0]["content"]["question"] == "Question 1?"


def test_an_answer_that_does_not_fit_the_schema_is_refused_without_its_text() -> None:
    answer = three_questions()
    answer["questions"][1]["extra"] = "PRIVATE-WEEK-WORDS"
    with pytest.raises(tasks.PracticeError) as refused:
        card.card_from_output("question_set", answer, 3)
    assert "PRIVATE-WEEK-WORDS" not in str(refused.value)
    assert "question_set" in str(refused.value)


def test_an_answer_with_more_items_than_asked_for_is_refused() -> None:
    with pytest.raises(tasks.PracticeError, match="3 questions"):
        card.card_from_output("question_set", three_questions(), 2)


def test_an_answer_with_a_repeated_answer_is_refused_by_number() -> None:
    answer = {"questions": [question(distractors=["A snapshot", "A remote"])]}
    with pytest.raises(tasks.PracticeError, match="question 1"):
        card.card_from_output("question_set", answer, 3)


def test_an_unknown_kind_is_refused() -> None:
    with pytest.raises(tasks.PracticeError, match="question_set"):
        card.card_from_output("poster", {}, 3)


# --- the mentor's choice on one item -----------------------------------------------------------


def pending_card() -> list[dict[str, Any]]:
    return card.card_from_output("question_set", three_questions(), 3)


def test_marking_an_item_changes_only_that_item_and_leaves_the_old_card_alone() -> None:
    old = pending_card()
    before = copy.deepcopy(old)
    new = card.mark(old, "i2", "kept")
    assert [item["state"] for item in new] == ["pending", "kept", "pending"]
    assert old == before


def test_a_mentor_may_change_their_mind() -> None:
    first = card.mark(pending_card(), "i1", "dropped")
    again = card.mark(first, "i1", "kept")
    assert again[0]["state"] == "kept"


def test_an_item_that_is_not_in_the_card_is_refused() -> None:
    with pytest.raises(tasks.PracticeError, match="i9"):
        card.mark(pending_card(), "i9", "kept")


@pytest.mark.parametrize("bad", ["approved", "KEPT", "", "ready"])
def test_a_state_that_an_item_cannot_have_is_refused(bad: str) -> None:
    with pytest.raises(tasks.PracticeError, match="pending, kept, dropped"):
        card.mark(pending_card(), "i1", bad)


# --- the state of the whole set ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        (["pending", "pending", "pending"], "ready"),
        (["kept", "pending", "pending"], "kept"),
        (["kept", "dropped", "pending"], "kept"),
        (["dropped", "dropped", "dropped"], "dropped"),
        (["dropped", "pending", "dropped"], "ready"),
        (["kept", "kept", "kept"], "kept"),
    ],
)
def test_a_set_is_kept_when_one_item_is_kept_and_dropped_only_when_all_are(
    states: list[str], expected: str
) -> None:
    items = pending_card()
    for item, state in zip(items, states, strict=True):
        item["state"] = state
    assert card.set_state(items) == expected


def test_the_kept_items_are_the_ones_a_build_would_pack() -> None:
    items = card.mark(card.mark(pending_card(), "i1", "kept"), "i3", "kept")
    assert [item["id"] for item in card.kept_items(items)] == ["i1", "i3"]


# --- editing one item (slice 3b-ii) -------------------------------------------------------------


def reviewed_questions() -> list[dict[str, Any]]:
    items = card.card_from_output("question_set", three_questions(), 3)
    return card.mark(card.mark(items, "i1", "kept"), "i2", "kept")


def test_an_edit_replaces_one_item_and_puts_only_that_item_back_to_pending() -> None:
    items = reviewed_questions()
    new = question(question="A better question?")
    edited = card.edit("question_set", items, "i2", new, 3)
    assert [item["state"] for item in edited] == ["kept", "pending", "pending"]
    assert edited[1]["content"] == new
    assert edited[0] == items[0] and edited[2] == items[2]


def test_an_edit_leaves_the_card_it_was_given_and_the_new_content_alone() -> None:
    items = reviewed_questions()
    before = copy.deepcopy(items)
    new = question(question="A better question?")
    edited = card.edit("question_set", items, "i2", new, 3)
    new["question"] = "changed afterwards"
    assert items == before
    assert edited[1]["content"]["question"] == "A better question?"


def test_an_edit_of_an_item_that_is_not_there_is_not_found() -> None:
    with pytest.raises(tasks.PracticeNotFound, match="i9"):
        card.edit("question_set", reviewed_questions(), "i9", question(), 3)


def test_an_exercise_may_change_from_matching_to_ordering() -> None:
    items = card.card_from_output(
        "drag_and_drop", {"exercises": [matching(), ordering()]}, 2
    )
    edited = card.edit("drag_and_drop", items, "i1", ordering(), 2)
    assert edited[0]["content"]["kind"] == "ordering"


def test_an_edited_scenario_is_checked_as_a_whole() -> None:
    items = card.card_from_output("branching", scenario(), 5)
    longer = scenario(title="A longer scenario")
    assert card.edit("branching", items, "i1", longer, 5)[0]["content"] == longer
    broken = scenario(start="nowhere")
    with pytest.raises(tasks.PracticeError):
        card.edit("branching", items, "i1", broken, 5)


def test_an_edited_scenario_may_not_have_more_scenes_than_were_asked_for() -> None:
    items = card.card_from_output("branching", scenario(), 3)
    bigger = scenario()
    bigger["nodes"].append(bigger["nodes"][1] | {"id": "extra"})
    with pytest.raises(tasks.PracticeError, match="3"):
        card.edit("branching", items, "i1", bigger, 3)


@pytest.mark.parametrize(
    ("content", "field"),
    [
        ({k: v for k, v in question().items() if k != "explanation"}, "explanation"),
        (question(question="x" * 400), "question"),
        (question(distractors=["only one"]), "distractors"),
        (question(correct_answer="See https://example.invalid"), "correct_answer"),
        ({**question(), "extra": "not allowed"}, "questions"),
    ],
)
def test_an_edit_that_does_not_fit_is_refused_and_names_the_field_not_the_text(
    content: dict[str, Any], field: str
) -> None:
    items = reviewed_questions()
    before = copy.deepcopy(items)
    with pytest.raises(tasks.PracticeError) as caught:
        card.edit("question_set", items, "i2", content, 3)
    message = str(caught.value)
    assert field in message and "Nothing was saved" in message
    assert "xxxx" not in message and "example.invalid" not in message
    assert "not allowed" not in message
    assert items == before


@pytest.mark.parametrize("content", [None, "text", ["a"], 3])
def test_content_that_is_not_an_object_is_refused(content: Any) -> None:
    with pytest.raises(tasks.PracticeError):
        card.edit("question_set", reviewed_questions(), "i2", content, 3)


def test_an_edit_that_repeats_an_answer_is_refused_like_a_draft_would_be() -> None:
    same = question(correct_answer="A snapshot", distractors=["a  snapshot", "B"])
    with pytest.raises(tasks.PracticeError) as caught:
        card.edit("question_set", reviewed_questions(), "i2", same, 3)
    assert str(caught.value) == messages.PRACTICE_QUESTION_REPEATS.format(number=2)

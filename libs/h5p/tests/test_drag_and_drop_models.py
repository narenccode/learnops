"""FR-S-12 (slice 5): the input models of the drag-and-drop writer. Made-up test data; no file is written."""

from typing import Any

import pytest
from pydantic import ValidationError

from h5p import DragAndDropSet, Matching, Ordering, Pair


def _pairs(count: int = 3) -> tuple[Pair, ...]:
    return tuple(
        Pair(item=f"Item {n}", target=f"Target {n}") for n in range(1, count + 1)
    )


def _matching(**changes: Any) -> Matching:
    values: dict[str, Any] = {"instruction": "Match each item.", "pairs": _pairs()}
    return Matching(**{**values, **changes})


def _ordering(**changes: Any) -> Ordering:
    values: dict[str, Any] = {
        "instruction": "Put the steps in order.",
        "steps": ("First", "Second", "Third"),
    }
    return Ordering(**{**values, **changes})


def test_a_matching_keeps_its_pairs_in_order() -> None:
    assert [p.item for p in _matching().pairs] == ["Item 1", "Item 2", "Item 3"]


@pytest.mark.parametrize("count", [0, 1, 9])
def test_a_matching_has_two_to_eight_pairs(count: int) -> None:
    with pytest.raises(ValidationError):
        _matching(pairs=_pairs(count))


@pytest.mark.parametrize("count", [2, 8])
def test_the_edges_of_that_range_are_allowed(count: int) -> None:
    assert len(_matching(pairs=_pairs(count)).pairs) == count


def test_two_pairs_may_not_share_an_item_or_a_target() -> None:
    same_item = (Pair(item="A", target="X"), Pair(item="A", target="Y"))
    same_target = (Pair(item="A", target="X"), Pair(item="B", target="X"))
    for pairs in (same_item, same_target):
        with pytest.raises(ValidationError) as refused:
            _matching(pairs=pairs)
        assert "differ" in str(refused.value)


@pytest.mark.parametrize("count", [0, 2, 9])
def test_an_ordering_has_three_to_eight_steps(count: int) -> None:
    with pytest.raises(ValidationError):
        _ordering(steps=tuple(f"Step {n}" for n in range(count)))


def test_two_steps_may_not_be_the_same() -> None:
    with pytest.raises(ValidationError) as refused:
        _ordering(steps=("Mix", "Bake", "Mix"))
    assert "differ" in str(refused.value)


@pytest.mark.parametrize("text", ["", "   "])
def test_text_may_not_be_empty(text: str) -> None:
    with pytest.raises(ValidationError):
        _matching(instruction=text)
    with pytest.raises(ValidationError):
        _ordering(steps=("A", text, "C"))
    with pytest.raises(ValidationError):
        Pair(item=text, target="X")


def test_a_set_needs_a_title_and_one_to_ten_exercises() -> None:
    one = DragAndDropSet(title="Practice: Setup", exercises=(_matching(),))
    assert len(one.exercises) == 1
    for exercises in ((), tuple(_ordering() for _ in range(11))):
        with pytest.raises(ValidationError):
            DragAndDropSet(title="Practice: Setup", exercises=exercises)
    with pytest.raises(ValidationError):
        DragAndDropSet(title="  ", exercises=(_matching(),))


def test_a_title_that_is_empty_without_angle_brackets_is_refused() -> None:
    with pytest.raises(ValidationError):
        DragAndDropSet(title="<>", exercises=(_matching(),))


def test_the_models_are_frozen() -> None:
    exercise = _matching()
    with pytest.raises(ValidationError):
        exercise.instruction = "Changed"


def test_text_is_limited_to_what_the_model_task_can_return() -> None:
    too_long = "x" * 121
    with pytest.raises(ValidationError):
        Pair(item=too_long, target="ok")
    with pytest.raises(ValidationError):
        Pair(item="ok", target=too_long)
    with pytest.raises(ValidationError):
        Ordering(instruction="Order them.", steps=("a", "b", "s" * 161))
    with pytest.raises(ValidationError):
        Matching(
            instruction="i" * 301,
            pairs=(Pair(item="a", target="1"), Pair(item="b", target="2")),
        )
    Pair(item="x" * 120, target="y" * 120)  # the limit itself is allowed

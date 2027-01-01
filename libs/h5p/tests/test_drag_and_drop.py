"""FR-S-12 (slice 5): the drag-and-drop writer. Made-up test data; no .h5p file is written to disk.

The structure checked here is the one of two H5P.DragQuestion 1.15 files made by hand on the lab Moodle
5.3 (a matching and an ordering exercise), which also played inside an H5P.QuestionSet. Only the names of
the fields are copied into this file; the lab's files are not in the repository (B7 R5).
"""

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from h5p import (
    DragAndDropSet,
    Matching,
    Ordering,
    Pair,
    write_drag_and_drop,
)

ELEMENT_KEYS = {
    "x", "y", "width", "height", "dropZones", "type", "backgroundOpacity", "multiple",
}  # fmt: skip
ZONE_KEYS = {
    "x", "y", "width", "height", "correctElements", "showLabel", "backgroundOpacity",
    "tipsAndFeedback", "single", "autoAlign", "label",
}  # fmt: skip
TYPE_KEYS = {"library", "params", "subContentId", "metadata"}
DEPENDENCIES = {
    ("H5P.QuestionSet", 1, 21),
    ("H5P.DragQuestion", 1, 15),
    ("H5P.AdvancedText", 1, 1),
    ("FontAwesome", 4, 5),
    ("H5P.JoubelUI", 1, 3),
    ("H5P.FontIcons", 1, 0),
    ("H5P.Transition", 1, 0),
    ("H5P.Components", 1, 0),
    ("jQuery.ui", 1, 10),
    ("H5P.Question", 1, 5),
}
ANIMALS = (("Cat", "Meow"), ("Dog", "Woof"), ("Cow", "Moo"))
STEPS = ("Boil water", "Add tea leaves", "Pour into cup")


def _matching(**changes: Any) -> Matching:
    values: dict[str, Any] = {
        "instruction": "Match each animal to its sound.",
        "pairs": tuple(Pair(item=i, target=t) for i, t in ANIMALS),
    }
    return Matching(**{**values, **changes})


def _ordering(**changes: Any) -> Ordering:
    values: dict[str, Any] = {"instruction": "Put the steps in order.", "steps": STEPS}
    return Ordering(**{**values, **changes})


def _set(
    *exercises: Matching | Ordering, title: str = "Practice: Week 1"
) -> DragAndDropSet:
    return DragAndDropSet(title=title, exercises=exercises or (_matching(),))


def _read(data: bytes) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return (
            json.loads(archive.read("h5p.json")),
            json.loads(archive.read("content/content.json")),
            archive.namelist(),
        )


def _questions(data: bytes) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = _read(data)[1]["questions"]
    return questions


def _text(html_text: str) -> str:
    """The words inside the one tag the writer puts around them."""
    return html_text.split(">", 1)[1].rsplit("<", 1)[0]


def _task(question: dict[str, Any]) -> dict[str, Any]:
    task: dict[str, Any] = question["params"]["question"]["task"]
    return task


def _canvas_height(question: dict[str, Any]) -> int:
    height: int = question["params"]["question"]["settings"]["size"]["height"]
    return height


def _pairs_as_placed(question: dict[str, Any]) -> list[tuple[str, str]]:
    """(item text, zone label) for every zone, read back the way a learner's answer is marked."""
    task = _task(question)
    placed = []
    for zone in task["dropZones"]:
        (index,) = zone["correctElements"]
        element = task["elements"][int(index)]
        placed.append((_text(element["type"]["params"]["text"]), _text(zone["label"])))
    return placed


def test_the_file_holds_only_the_two_documents_and_no_library_folder() -> None:
    _, _, names = _read(write_drag_and_drop(_set()))
    assert names == ["h5p.json", "content/content.json"]


def test_the_set_is_a_question_set_and_lists_the_drag_question_libraries() -> None:
    meta, content, _ = _read(write_drag_and_drop(_set(_matching(), _ordering())))
    assert meta["mainLibrary"] == "H5P.QuestionSet"
    listed = {
        (d["machineName"], d["majorVersion"], d["minorVersion"])
        for d in meta["preloadedDependencies"]
    }
    assert listed == DEPENDENCIES
    assert [q["library"] for q in content["questions"]] == ["H5P.DragQuestion 1.15"] * 2


def test_each_question_has_the_fields_the_lab_file_has() -> None:
    (question,) = _questions(write_drag_and_drop(_set()))
    assert set(question) == {"library", "subContentId", "metadata", "params"}
    assert set(question["metadata"]) == {"contentType", "license", "title"}
    task = _task(question)
    for element in task["elements"]:
        assert set(element) == ELEMENT_KEYS
        assert set(element["type"]) == TYPE_KEYS
        assert element["type"]["library"] == "H5P.AdvancedText 1.1"
        assert element["dropZones"] == [str(n) for n in range(len(task["dropZones"]))]
        assert element["multiple"] is False
    for zone in task["dropZones"]:
        assert set(zone) == ZONE_KEYS
        assert zone["showLabel"] is True


def test_every_item_is_marked_correct_on_its_own_target() -> None:
    (question,) = _questions(write_drag_and_drop(_set()))
    assert sorted(_pairs_as_placed(question)) == sorted(ANIMALS)
    assert [_text(z["label"]) for z in _task(question)["dropZones"]] == [
        t for _, t in ANIMALS
    ]


def test_steps_go_on_zones_named_step_1_to_n_in_their_right_order() -> None:
    (question,) = _questions(write_drag_and_drop(_set(_ordering())))
    assert _pairs_as_placed(question) == [
        (step, f"Step {n}") for n, step in enumerate(STEPS, start=1)
    ]


def test_the_items_are_not_laid_out_in_their_answer_order() -> None:
    for exercise in (_matching(), _ordering()):
        (question,) = _questions(write_drag_and_drop(_set(exercise)))
        task = _task(question)
        in_the_box = [_text(e["type"]["params"]["text"]) for e in task["elements"]]
        in_answer_order = [item for item, _ in _pairs_as_placed(question)]
        assert in_the_box != in_answer_order
        assert sorted(in_the_box) == sorted(in_answer_order)


def test_two_items_are_swapped_not_left_in_place() -> None:
    pairs = (Pair(item="Cat", target="Meow"), Pair(item="Dog", target="Woof"))
    (question,) = _questions(write_drag_and_drop(_set(_matching(pairs=pairs))))
    assert [
        _text(e["type"]["params"]["text"]) for e in _task(question)["elements"]
    ] == ["Dog", "Cat"]


def test_the_same_input_gives_the_same_bytes_and_ids() -> None:
    assert write_drag_and_drop(_set(_matching(), _ordering())) == write_drag_and_drop(
        _set(_matching(), _ordering())
    )


def test_ids_differ_between_exercises_and_inside_one() -> None:
    questions = _questions(write_drag_and_drop(_set(_matching(), _ordering())))
    ids = [q["subContentId"] for q in questions]
    for question in questions:
        ids += [e["type"]["subContentId"] for e in _task(question)["elements"]]
    assert len(ids) == len(set(ids))


def test_text_is_written_as_text_never_as_markup() -> None:
    hostile = "<script>alert(1)</script>"
    exercise = _matching(
        instruction=f"Match {hostile}",
        pairs=(
            Pair(item=f"a {hostile}", target=f"b {hostile}"),
            Pair(item="c", target="d"),
        ),
    )
    data = write_drag_and_drop(_set(exercise, title=f"T {hostile}"))
    raw = zipfile.ZipFile(io.BytesIO(data)).read("content/content.json").decode()
    manifest = zipfile.ZipFile(io.BytesIO(data)).read("h5p.json").decode()
    assert "<script>" not in raw and "&lt;script&gt;" in raw
    assert "<" not in json.loads(manifest)["title"]
    (question,) = _questions(data)
    assert "<" not in question["metadata"]["title"]


def test_the_boxes_stay_inside_the_canvas_and_do_not_overlap() -> None:
    for exercise in (
        _matching(),
        _ordering(),
        _ordering(steps=tuple(f"Step text {n} " + "word " * 25 for n in range(8))),
        _matching(
            pairs=tuple(Pair(item=f"item {n}", target=f"target {n}") for n in range(8))
        ),
    ):
        (question,) = _questions(write_drag_and_drop(_set(exercise)))
        task = _task(question)
        size = question["params"]["question"]["settings"]["size"]
        width_em, height_em = size["width"] / 16, size["height"] / 16
        boxes = [
            (
                b["x"] / 100 * width_em,
                b["y"] / 100 * height_em,
                b["width"],
                b["height"],
            )
            for b in (*task["elements"], *task["dropZones"])
        ]
        for left, top, width, height in boxes:
            assert left >= 0 and top >= 0
            assert left + width <= width_em + 1e-6
            assert top + height <= height_em + 1e-6
        for n, a in enumerate(boxes):
            for b in boxes[n + 1 :]:
                apart = (
                    a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                    or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]
                )  # fmt: skip
                assert apart


def test_a_taller_set_gets_a_taller_canvas() -> None:
    few = _questions(write_drag_and_drop(_set(_matching())))[0]
    many = _questions(
        write_drag_and_drop(
            _set(
                _matching(
                    pairs=tuple(Pair(item=f"i{n}", target=f"t{n}") for n in range(8))
                )
            )
        )
    )[0]
    assert _canvas_height(many) > _canvas_height(few) >= 310


def test_nothing_is_graded_or_written_to_disk(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.chdir(tmp_path)
    write_drag_and_drop(_set(_matching(), _ordering()))
    assert list(tmp_path.iterdir()) == []  # B7 R5: the bytes are returned, never a file

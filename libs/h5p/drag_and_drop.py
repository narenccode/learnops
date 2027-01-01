"""The writer for drag-and-drop practice items: H5P.DragQuestion inside an H5P.QuestionSet (B7, design 15.6).

The structure follows two files made by hand on the lab Moodle 5.3 (a matching and an ordering exercise) that
also played inside a question set. Everything that is not geometry, text or an id is copied from them:
what a learner sees is the H5P player's, not ours. **Ordering has no type of its own**: it is drop zones
labelled Step 1 to Step n, each with the step that belongs there.

An exercise is laid out in two columns, drop zones on the left in their answer order and the draggable items
on the right in a fixed shuffled order (never the answer order), one row each. Sizes are in em and
positions in percent, as the player stores them; the canvas grows with the number of rows and the length
of the text (the model task limits both). The numbers are an estimate of how text wraps: whether they fit
on a real page is part of the lab check of design 15.6.
"""

import hashlib
import math
import textwrap
import uuid
from typing import Any

from h5p.models import DragAndDropSet, Matching, Ordering
from h5p.package import (
    DRAG_QUESTION,
    DRAG_QUESTION_DEPENDENCIES,
    QUESTION_SET,
    as_html,
    as_title,
    build_package,
    library_name,
)
from h5p.question_set import question_set_content

_CANVAS_WIDTH_PX = (
    620  # the lab files' size; the player scales the canvas and its font together
)
_MIN_CANVAS_HEIGHT_PX = 310
_PX_PER_EM = 16
_WIDTH_EM = _CANVAS_WIDTH_PX / _PX_PER_EM
_BOX_WIDTH_EM = 12.0
_LEFT_EM = 1.5
_RIGHT_EM = _WIDTH_EM - _BOX_WIDTH_EM - _LEFT_EM
_MARGIN_EM = 1.0
_GAP_EM = 0.75
_LINE_EM = 1.3
_PADDING_EM = 0.8
_MIN_BOX_EM = 2.5
_CHARS_PER_LINE = 20  # fewer than fit on average, so that the box is not too small


def _box_height(text: str) -> float:
    lines = max(1, len(textwrap.wrap(text, width=_CHARS_PER_LINE)))
    return max(_MIN_BOX_EM, _PADDING_EM + _LINE_EM * lines)


def _shuffled(seed: str, count: int) -> list[int]:
    """A fixed order of 0..count-1 that is never 0..count-1 itself, so an item is not handed over in place."""
    order = sorted(
        range(count),
        key=lambda n: hashlib.sha256(f"{seed}\n{n}".encode()).hexdigest(),
    )
    return order[1:] + order[:1] if order == list(range(count)) else order


def _id(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, seed))


def _round(number: float) -> float:
    return round(number, 2)


def _exercise_parts(exercise: Matching | Ordering) -> tuple[list[str], list[str]]:
    """(the text of each drop zone, the text of the item that belongs on it), both in answer order."""
    if isinstance(exercise, Matching):
        return (
            [pair.target for pair in exercise.pairs],
            [pair.item for pair in exercise.pairs],
        )
    return (
        [f"Step {number}" for number in range(1, len(exercise.steps) + 1)],
        list(exercise.steps),
    )


def _layout(zone_texts: list[str], item_texts: list[str]) -> tuple[int, float, float]:
    """(canvas height in px, row pitch in em, canvas height in em)."""
    tallest = max(_box_height(text) for text in (*zone_texts, *item_texts))
    pitch = tallest + _GAP_EM
    needed = _MARGIN_EM * 2 + len(zone_texts) * pitch - _GAP_EM
    height_px = max(_MIN_CANVAS_HEIGHT_PX, math.ceil(needed * _PX_PER_EM))
    return height_px, pitch, height_px / _PX_PER_EM


def _content(
    title: str, position: int, exercise: Matching | Ordering
) -> dict[str, Any]:
    zone_texts, item_texts = _exercise_parts(exercise)
    count = len(zone_texts)
    seed = f"{title}\n{position}\n" + "\n".join(item_texts)
    order = _shuffled(
        seed, count
    )  # order[j]: which item sits in the j-th place of the right column
    height_px, pitch, height_em = _layout(zone_texts, item_texts)
    zone_ids = [str(number) for number in range(count)]

    def row(index: int, box: float) -> float:
        return _MARGIN_EM + index * pitch + (pitch - _GAP_EM - box) / 2

    elements = []
    for place, item in enumerate(order):
        text = item_texts[item]
        box = _box_height(text)
        elements.append(
            {
                "x": _round(_RIGHT_EM / _WIDTH_EM * 100),
                "y": _round(row(place, box) / height_em * 100),
                "width": _BOX_WIDTH_EM,
                "height": _round(box),
                "dropZones": zone_ids,
                "type": {
                    "library": "H5P.AdvancedText 1.1",
                    "params": {"text": f"<p>{as_html(text)}</p>"},
                    "subContentId": _id(f"{seed}\nitem\n{item}"),
                    "metadata": {
                        "contentType": "Text",
                        "license": "U",
                        "title": "Untitled Text",
                    },
                },
                "backgroundOpacity": 100,
                "multiple": False,
            }
        )
    zones = []
    for index, text in enumerate(zone_texts):
        box = _box_height(text)
        zones.append(
            {
                "x": _round(_LEFT_EM / _WIDTH_EM * 100),
                "y": _round(row(index, box) / height_em * 100),
                "width": _BOX_WIDTH_EM,
                "height": _round(box),
                "correctElements": [str(order.index(index))],
                "showLabel": True,
                "backgroundOpacity": 100,
                "tipsAndFeedback": {"tip": ""},
                "single": False,
                "autoAlign": False,
                "label": f"<div>{as_html(text)}</div>",
            }
        )
    return {
        "scoreShow": "Check",
        "submit": "Submit",
        "tryAgain": "Retry",
        "scoreExplanation": "Correct answers give +1 point. Incorrect answers give -1 point. The lowest possible score is 0.",
        "question": {
            "settings": {"size": {"width": _CANVAS_WIDTH_PX, "height": height_px}},
            "task": {"elements": elements, "dropZones": zones},
        },
        "overallFeedback": [{"from": 0, "to": 100}],
        "behaviour": {
            "enableRetry": True,
            "enableCheckButton": True,
            "singlePoint": False,
            "applyPenalties": True,
            "enableScoreExplanation": True,
            "dropZoneHighlighting": "dragging",
            "autoAlignSpacing": 2,
            "enableFullScreen": False,
            "showScorePoints": True,
            "showTitle": True,
            "dragHandleVisibility": True,
        },
        "grabbablePrefix": "Grabbable {num} of {total}.",
        "grabbableSuffix": "Placed in dropzone {num}.",
        "dropzonePrefix": "Dropzone {num} of {total}.",
        "noDropzone": "No dropzone.",
        "tipLabel": "Show tip.",
        "tipAvailable": "Tip available",
        "correctAnswer": "Correct answer",
        "wrongAnswer": "Wrong answer",
        "feedbackHeader": "Feedback",
        "scoreBarLabel": "You got :num out of :total points",
        "scoreExplanationButtonLabel": "Show score explanation",
        "a11yCheck": "Check the answers. The responses will be marked as correct, incorrect, or unanswered.",
        "a11yRetry": "Retry the task. Reset all responses and start the task over again.",
        "localize": {"fullscreen": "Fullscreen", "exitFullscreen": "Exit fullscreen"},
    }


def _question(
    title: str, position: int, exercise: Matching | Ordering
) -> dict[str, Any]:
    seed = f"{title}\n{position}\n{exercise.instruction}"
    return {
        "library": library_name(DRAG_QUESTION),
        "subContentId": _id(seed),
        "metadata": {
            "contentType": "Drag and Drop",
            "license": "U",
            # The instruction is the title the player shows above the exercise (showTitle), as text.
            "title": as_title(exercise.instruction),
        },
        "params": _content(title, position, exercise),
    }


def write_drag_and_drop(drag_and_drop: DragAndDropSet) -> bytes:
    """Return the bytes of a ``.h5p`` file: a question set of drag-and-drop exercises. Nothing is graded
    here (B7 rule R1) and no file is written: the caller stores the bytes (B7 R5)."""
    content = question_set_content(
        [
            _question(drag_and_drop.title, position, exercise)
            for position, exercise in enumerate(drag_and_drop.exercises)
        ]
    )
    return build_package(
        drag_and_drop.title,
        [QUESTION_SET, *DRAG_QUESTION_DEPENDENCIES],
        content,
    )

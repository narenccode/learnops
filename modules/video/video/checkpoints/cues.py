"""The activity idnumber and the cues.json entries of approved checkpoint chapters (FR-V-14).

Pure code: it reads nothing and writes nothing. A caller passes only chapters a mentor approved
(design 15.2 step 5), so a draft can never reach `cues.json`. Every cue is checked against the B6
cue contract and the video's length before it is returned.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

from contracts import check_within_duration, validate_cues
from media_paths import MAX_PATH_NUMBER, MIN_PATH_NUMBER

from video.checkpoints import cue_messages as messages

CUE_TYPE: Final = "h5p"
LABEL_PREFIX: Final = "Check: "

_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"  # B6.1: lowercase ASCII and single hyphens
_UPLOAD = re.compile(rf"(\d{{2}})-{_SLUG}/(\d{{2}})-{_SLUG}")
_LIVE = re.compile(rf"live-({_SLUG})/(\d{{2}})-{_SLUG}")
_IDNUMBER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # B1.2 rule 6


class CueError(Exception):
    """A cue cannot be built; the message says why and what to do. It never holds lesson text."""


@dataclass(frozen=True)
class ApprovedChapter:
    """What a cue needs from one approved chapter: its number, title, end (seconds) and idnumber."""

    number: int
    title: str
    end: float
    idnumber: str


def _whole(value: object, low: int, high: int | None = None) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and low <= value
        and (high is None or value <= high)
    )


def idnumber(lesson_id: str, revision: int, chapter_number: int) -> str:
    """`cp-<module>-<lesson>-r<revision>-<chapter>`; `cp-live-<cohort>-<nn>-r<revision>-<chapter>`
    for a live class (design 15.3). `lesson_id` is the lesson's folder below the course, whose
    numbers never change, so the name does not move when a title is edited. A new revision gives
    new names: an idnumber is never reused for different content (B1.2 rule 6)."""
    if not _whole(revision, 1):
        raise CueError(messages.BAD_REVISION)
    if not _whole(chapter_number, MIN_PATH_NUMBER, MAX_PATH_NUMBER):
        raise CueError(messages.BAD_CHAPTER)
    chapter = f"{chapter_number:02d}"
    if isinstance(lesson_id, str) and (found := _UPLOAD.fullmatch(lesson_id)):
        return f"cp-{found[1]}-{found[2]}-r{revision}-{chapter}"
    if isinstance(lesson_id, str) and (found := _LIVE.fullmatch(lesson_id)):
        return f"cp-live-{found[1]}-{found[2]}-r{revision}-{chapter}"
    raise CueError(messages.BAD_LESSON.format(lesson=str(lesson_id)[:80]))


def _time_ok(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def _one_line(title: object) -> str:
    return " ".join(title.split()) if isinstance(title, str) else ""


def build_cues(
    chapters: Sequence[ApprovedChapter], *, duration_s: float
) -> list[dict[str, Any]]:
    """One cue per approved chapter, at the chapter's end, in time order. Nothing approved gives an
    empty list, which is a valid `cues.json`. Raises `CueError` and builds nothing when any chapter
    cannot have a valid cue, so a file is never half written."""
    if not _time_ok(duration_s):
        raise CueError(messages.BAD_DURATION)
    seen_numbers: set[int] = set()
    seen_names: set[str] = set()
    built: list[tuple[float, int, dict[str, Any]]] = []
    for chapter in chapters:
        if not _whole(chapter.number, MIN_PATH_NUMBER, MAX_PATH_NUMBER):
            raise CueError(messages.BAD_CHAPTER_NUMBER)
        if chapter.number in seen_numbers or chapter.idnumber in seen_names:
            raise CueError(messages.TWICE.format(number=chapter.number))
        seen_numbers.add(chapter.number)
        seen_names.add(chapter.idnumber)
        if not _IDNUMBER.fullmatch(chapter.idnumber):
            raise CueError(messages.BAD_IDNUMBER.format(number=chapter.number))
        # The name ends in the chapter's own two digits (design 15.3), so a cue can never point at
        # another chapter's activity.
        if not chapter.idnumber.endswith(f"-{chapter.number:02d}"):
            raise CueError(messages.WRONG_CHAPTER.format(number=chapter.number))
        if not _time_ok(chapter.end):
            raise CueError(messages.BAD_TIME.format(number=chapter.number))
        title = _one_line(chapter.title)
        if not title:
            raise CueError(messages.NO_TITLE.format(number=chapter.number))
        if chapter.end > duration_s:
            raise CueError(messages.AFTER_THE_END.format(number=chapter.number))
        cue = {
            "t": chapter.end,
            "type": CUE_TYPE,
            "ref": chapter.idnumber,
            "label": f"{LABEL_PREFIX}{title}",
            "required": False,  # a checkpoint can always be skipped (design 15.3)
        }
        built.append((chapter.end, chapter.number, cue))
    result = [cue for _, _, cue in sorted(built, key=lambda item: item[:2])]
    # The contract is the last word: the same checks every reader of the file will run.
    report = validate_cues(result)
    if not report.errors:
        report = check_within_duration(duration_s, cues=result)
    if report.errors:
        raise CueError(messages.INVALID.format(detail=report.errors[0].code))
    return result

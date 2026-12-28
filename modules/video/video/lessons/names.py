"""Folder names from the form's numbers and titles (PRD B6.1: lowercase ASCII, hyphens, two digits)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from media_paths import MAX_PATH_NUMBER, MIN_PATH_NUMBER, course_lesson_path

from video.lessons import messages

MAX_TITLE = 200
MAX_SLUG = 60


class FormError(Exception):
    """A form value cannot be used; the message says which and what to do."""


@dataclass(frozen=True)
class LessonNames:
    lesson_id: str  # the path below the course folder (B6.3)
    path: str  # the lesson folder, relative (C-08)
    title: str

    @property
    def course_slug(self) -> str:
        """Read from the folder itself, so the record and the folder cannot name different courses."""
        return self.path.split("/")[1]


def clean_title(value: str, name: str) -> str:
    title = " ".join(value.split())
    # isprintable() also refuses invisible and direction-changing characters.
    if not 0 < len(title) <= MAX_TITLE or not title.isprintable():
        raise FormError(messages.BAD_TITLE.format(name=name))
    return title


def slugify(title: str, name: str) -> str:
    """'Branches & Merging' -> 'branches-merging'; accents are dropped, other scripts cannot name a folder."""
    plain = (
        unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    )
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:MAX_SLUG].rstrip("-")
    if not slug:
        raise FormError(messages.NO_SLUG.format(name=name))
    return slug


def _number(value: int, name: str) -> int:
    if isinstance(value, bool) or not MIN_PATH_NUMBER <= value <= MAX_PATH_NUMBER:
        raise FormError(messages.BAD_NUMBER.format(name=name))
    return value


def lesson_names(
    course_slug: str,
    module_number: int,
    module_title: str,
    lesson_number: int,
    lesson_title: str,
) -> LessonNames:
    title = clean_title(lesson_title, "lesson")
    path = course_lesson_path(
        course_slug,
        _number(module_number, "module"),
        slugify(clean_title(module_title, "module"), "module"),
        _number(lesson_number, "lesson"),
        slugify(title, "lesson"),
    ).rstrip("/")
    return LessonNames("/".join(path.split("/")[-2:]), path, title)

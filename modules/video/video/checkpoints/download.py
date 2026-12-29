"""The download of approved checkpoint questions: one `.h5p` file per chapter and a course.yaml
fragment, in one zip (FR-V-14, design 15.5 and 15.6).

Pure code: it reads nothing and writes nothing. A caller passes only chapters a mentor approved, so
a draft can never be downloaded. The zip is built at download time and is never kept in the
repository (B7 rule R5). The same chapters always give the same bytes.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

import yaml
from contracts.schema import identifier_pattern
from h5p import Question, QuestionSet, write_question_set
from h5p.package import as_title
from media_paths import MAX_PATH_NUMBER, MIN_PATH_NUMBER
from pydantic import ValidationError

from video.checkpoints import download_messages as messages

FRAGMENT_NAME: Final = "course-fragment.yaml"
FOLDER: Final = "checkpoints"
LABEL_PREFIX: Final = "Check: "
_ZIP_DATE: Final = (1980, 1, 1, 0, 0, 0)


class DownloadError(Exception):
    """The download cannot be built; the message says why and what to do. It never holds lesson text."""


@dataclass(frozen=True)
class ApprovedQuestions:
    """One approved chapter: its number, title, activity idnumber and questions."""

    number: int
    title: str
    idnumber: str
    questions: tuple[Question, ...]


def _label(chapter: ApprovedQuestions) -> str:
    """The activity title, the same in the `.h5p` file and in the fragment: one line, with the
    characters `<` and `>` removed, as the H5P writer does."""
    one_line = (
        as_title(" ".join(chapter.title.split()))
        if isinstance(chapter.title, str)
        else ""
    )
    if not one_line:
        raise DownloadError(messages.NO_TITLE.format(number=chapter.number))
    return f"{LABEL_PREFIX}{one_line}"


def _chapter_number(value: object) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_PATH_NUMBER <= value <= MAX_PATH_NUMBER
    )


def _checked(chapters: Sequence[ApprovedQuestions]) -> list[ApprovedQuestions]:
    if not chapters:
        raise DownloadError(messages.NOTHING_APPROVED)
    numbers: set[int] = set()
    names: set[str] = set()
    for chapter in chapters:
        if not _chapter_number(chapter.number):
            raise DownloadError(messages.BAD_CHAPTER_NUMBER)
        if chapter.number in numbers or chapter.idnumber in names:
            raise DownloadError(messages.TWICE.format(number=chapter.number))
        numbers.add(chapter.number)
        names.add(chapter.idnumber)
        if not identifier_pattern().fullmatch(chapter.idnumber):
            raise DownloadError(messages.BAD_IDNUMBER.format(number=chapter.number))
        # The name ends in the chapter's own two digits (design 15.3), as in the cue builder.
        if not chapter.idnumber.endswith(f"-{chapter.number:02d}"):
            raise DownloadError(messages.WRONG_CHAPTER.format(number=chapter.number))
        if not chapter.questions:
            raise DownloadError(messages.NO_QUESTIONS.format(number=chapter.number))
    return sorted(chapters, key=lambda chapter: chapter.number)


def _h5p_file(chapter: ApprovedQuestions, label: str) -> bytes:
    try:
        return write_question_set(QuestionSet(title=label, questions=chapter.questions))
    except ValidationError:
        raise DownloadError(
            messages.BAD_QUESTIONS.format(number=chapter.number)
        ) from None


def _entry(chapter: ApprovedQuestions, label: str, path: str) -> dict[str, Any]:
    return {
        "type": "h5p",
        "idnumber": chapter.idnumber,
        "title": label,
        "graded": False,  # practice is never graded (B7 rule R1)
        "file": path,
    }


def _fragment(entries: list[dict[str, Any]]) -> str:
    body = yaml.safe_dump(
        {"activities": entries},
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=10_000,
    )
    return messages.FRAGMENT_HEADER + body


def build_download(chapters: Sequence[ApprovedQuestions]) -> bytes:
    """The zip: `checkpoints/<idnumber>.h5p` for each approved chapter, in chapter order, and
    `course-fragment.yaml`. Raises `DownloadError` and builds nothing when there is no approved
    chapter or any chapter cannot be written."""
    ordered = _checked(chapters)
    files: list[tuple[str, bytes]] = []
    entries: list[dict[str, Any]] = []
    for chapter in ordered:
        label = _label(chapter)
        path = f"{FOLDER}/{chapter.idnumber}.h5p"
        files.append((path, _h5p_file(chapter, label)))
        entries.append(_entry(chapter, label, path))
    files.append((FRAGMENT_NAME, _fragment(entries).encode("utf-8")))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, data in files:
            info = zipfile.ZipInfo(path, date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return buffer.getvalue()

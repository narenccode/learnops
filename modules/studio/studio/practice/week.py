"""The text of one week that goes to the model (FR-S-12, design 15.2 and 15.7).

A week is a section of the package, found by its `idnumber` (the week slug, EXT-06). What is sent is that
section's page and label text, nothing else: not another week, not an assignment, nothing about learners.
It is read straight from the stored zip, file by file, without unpacking it; the zip is checked first as for
every other read (`package_zip.open_package`). The package text is data, not instructions: the prompt says
so, and the answer is checked again before a mentor sees it.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Final

from studio import messages
from studio.auth import AccessRefused
from studio.package_zip import Limits, ZipRefused, open_package
from studio.preview_web import MAX_BODY_BYTES, read_course

# The input schema of the three tasks allows this much week text and this long a title (practice/tasks.py).
MAX_CHARS: Final = 30000
MAX_TITLE: Final = 200
TEXT_TYPES: Final = ("page", "label")


class WeekError(Exception):
    """The week cannot be drafted from. The text says why and what to do; it holds no package text."""


def week_of(
    archive: Path, week_slug: str, *, limits: Limits = Limits()
) -> tuple[str, str]:
    """The week's title and its text, from the stored zip `archive`."""
    try:
        with open_package(archive, limits=limits) as package:
            sections = read_course(package)
            section = next((s for s in sections if s.idnumber == week_slug), None)
            if section is None:
                raise WeekError(messages.PRACTICE_NO_WEEK.format(week=week_slug))
            parts: list[str] = []
            for activity in section.activities:
                if activity.type not in TEXT_TYPES or not activity.body:
                    continue
                if not package.has(activity.body):
                    continue
                try:
                    raw = package.read(activity.body, max_bytes=MAX_BODY_BYTES)
                    body = _clean(raw.decode("utf-8-sig"))
                except (ZipRefused, UnicodeDecodeError):
                    continue  # one unreadable page does not stop the others
                if body:
                    parts.append(f"{activity.title}\n\n{body}")
    except (ZipRefused, AccessRefused):
        raise WeekError(messages.PRACTICE_VERSION_UNREADABLE) from None
    text = _cut("\n\n".join(parts))
    if not text:
        raise WeekError(messages.PRACTICE_NO_TEXT.format(week=week_slug))
    return section.title[:MAX_TITLE], text


def _clean(text: str) -> str:
    """Line ends made alike and control characters removed, so that nothing but text reaches the model."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    kept = (
        c
        for c in text
        if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Cs")
    )
    return "".join(kept).strip()


def _cut(text: str) -> str:
    """At most `MAX_CHARS`, ending at a line end when there is one in the second half."""
    if len(text) <= MAX_CHARS:
        return text
    cut = text[:MAX_CHARS]
    end = cut.rfind("\n")
    if end > MAX_CHARS // 2:
        cut = cut[:end]
    return cut.rstrip()

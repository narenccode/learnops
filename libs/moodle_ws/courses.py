"""Look up one course (PRD B4 course structure; B4 §2b: by id or shortname, never by idnumber).

The answer's shape (`courses[]`, `warnings[]`) comes from the Moodle 5.3 source and was accepted on
the 5.3 lab (README). Anything that does not fit it is refused, so a doubtful answer is never
"not found".
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any, Final

from . import messages
from .client import MoodleClient
from .errors import InvalidParameters, UnexpectedResponse

LOOKUP_FUNCTION: Final = "core_course_get_courses_by_field"


@dataclass(frozen=True)
class Course:
    """`shortname` and `fullname` are as Moodle returns them, formatted for display. Treat them
    as untrusted text."""

    id: int
    shortname: str
    fullname: str


def find_course(
    client: MoodleClient,
    *,
    course_id: int | None = None,
    shortname: str | None = None,
) -> Course | None:
    """The course with this id or this shortname; pass exactly one.

    None means not found or not visible to the service account: Moodle's answer does not tell the
    two apart. Raises InvalidParameters before sending, UnexpectedResponse for an answer that is
    malformed or is not the course asked for, and otherwise what the client raises.
    """
    field, value = _key(course_id, shortname)
    answer = client.call(LOOKUP_FUNCTION, {"field": field, "value": value})
    rows = _rows(answer)
    if not rows:
        return None
    course = _course(rows)
    # Moodle 5.3 returns the shortname formatted for display: on the lab (17 Dec 2026) `T&1`
    # came back as `T&amp;1`. The comparison undoes that escaping; the Course keeps Moodle's text.
    returned = course.id if field == "id" else html.unescape(course.shortname)
    if returned != value:
        raise UnexpectedResponse(messages.COURSE_ANSWER_INVALID)
    return course


def _key(course_id: object, shortname: object) -> tuple[str, int | str]:
    if shortname is None and type(course_id) is int and course_id > 0:
        return "id", course_id
    if course_id is None and type(shortname) is str and shortname.strip():
        return "shortname", shortname
    raise InvalidParameters(messages.COURSE_LOOKUP_ARGUMENTS)


def _rows(answer: Any) -> list[Any]:
    """The `courses` list of an answer that has no warning."""
    if isinstance(answer, dict):
        rows = answer.get("courses")
        warnings = answer.get("warnings")
        if isinstance(rows, list) and isinstance(warnings, list) and not warnings:
            return rows
    raise UnexpectedResponse(messages.COURSE_ANSWER_INVALID)


def _course(rows: list[Any]) -> Course:
    if len(rows) == 1 and isinstance(rows[0], dict):
        number = rows[0].get("id")
        short = rows[0].get("shortname")
        full = rows[0].get("fullname")
        if type(number) is int and number > 0:
            if isinstance(short, str) and short and isinstance(full, str):
                return Course(id=number, shortname=short, fullname=full)
    raise UnexpectedResponse(messages.COURSE_ANSWER_INVALID)

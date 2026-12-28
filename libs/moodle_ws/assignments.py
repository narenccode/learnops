"""Typed reads of a course's assignments and their submissions (design §4.1 normalized models).

Support for FR-G-01. The models are library documentation, not contract text (guide on Q37). The
fields read here are the ones mod_assign_get_assignments and mod_assign_get_submissions returned on
the Moodle 5.3 lab on 7 December 2026. An answer that does not fit is UnexpectedResponse, never
partial data; unknown extra fields are ignored. Grading's own rules (skip team assignments, points
only, graded only when submitted) are not applied here.

A file is kept as its path relative to the site address, never a full URL (PRD C-08), and only if
the address is on the site itself, because a later download sends the token to that address.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal
from urllib.parse import urlsplit

from . import messages
from .client import MoodleClient, is_site_relative_path
from .errors import InvalidParameters, UnexpectedResponse

ASSIGNMENTS_FUNCTION: Final = "mod_assign_get_assignments"
SUBMISSIONS_FUNCTION: Final = "mod_assign_get_submissions"
# Moodle's warning "No submissions found" for an assignment with no submission records; the entry
# is still returned, with an empty list (MOODLE_503_STABLE, mod/assign/externallib.php).
NO_SUBMISSIONS_WARNING: Final = "3"
HTML_FORMAT: Final = (
    1  # Moodle's FORMAT_HTML; the 5.3 editor sends it (decision 0019, check 7)
)

GradingType = Literal["points", "scale", "none"]


@dataclass(frozen=True)
class Assignment:
    id: int
    cmid: int  # the key grading maps to the B1 idnumber (guide, #186, 25 Nov)
    course_id: int
    name: str
    # Holds the marking table; untrusted text. None when Moodle does not show the description yet
    # ("Always show description" off and submissions not open): Moodle then leaves both fields out.
    description: str | None
    description_format: int | None
    max_grade: int  # meaningful only when grading_type is "points"
    grading_type: GradingType  # from the sign of `grade` (decision 0019, check 2)
    marking_workflow: bool
    team_submission: bool
    submission_types: frozenset[
        str
    ]  # enabled submission plugins, such as onlinetext and file
    # `markingallocation` (0 or 1), or None when Moodle leaves it out or it is not a whole number.
    # Grading writes only when it is 0 (grading design §10.1 precondition 12; the guide, 26 Nov).
    marking_allocation: int | None = None


@dataclass(frozen=True)
class OnlineText:
    text: str
    format: int  # 1 is HTML


@dataclass(frozen=True)
class SubmittedFile:
    name: str
    size: int
    mimetype: str
    external: bool
    path: str | None  # relative to the site address; None for an external file


@dataclass(frozen=True)
class Submission:
    assignment_id: int
    user_id: int  # 0 on a group row (decision 0019, check 8)
    attempt_number: int
    status: str
    group_id: int
    time_modified: int
    grading_status: str
    online_text: OnlineText | None
    files: tuple[SubmittedFile, ...]


def get_assignments(client: MoodleClient, course_id: int) -> list[Assignment]:
    """The assignments of one course. A course with none gives an empty list."""
    if not _is_id(course_id):
        raise InvalidParameters(messages.ASSIGNMENT_READ_ARGUMENTS)
    answer = client.call(ASSIGNMENTS_FUNCTION, {"courseids": [course_id]})
    courses = _without_warnings(answer, "courses")
    if len(courses) != 1 or not isinstance(courses[0], dict):
        raise _unexpected()
    course = courses[0]
    if course.get("id") != course_id or type(course.get("id")) is not int:
        raise _unexpected()
    return [_assignment(row, course_id) for row in _list(course.get("assignments"))]


def get_submissions(
    client: MoodleClient, assignment_ids: Sequence[int]
) -> dict[int, list[Submission]]:
    """Every submission row of each assignment asked for, keyed by assignment id."""
    if (
        not isinstance(assignment_ids, list | tuple)
        or not assignment_ids
        or not all(_is_id(item) for item in assignment_ids)
        or len(set(assignment_ids)) != len(assignment_ids)
    ):
        raise InvalidParameters(messages.ASSIGNMENT_READ_ARGUMENTS)
    asked = list(assignment_ids)
    answer = client.call(SUBMISSIONS_FUNCTION, {"assignmentids": asked})
    if not isinstance(answer, dict):
        raise _unexpected()
    empty = _no_submissions(_list(answer.get("warnings")), asked)
    found: dict[int, list[Submission]] = {}
    for entry in _list(answer.get("assignments")):
        if not isinstance(entry, dict):
            raise _unexpected()
        number = entry.get("assignmentid")
        if number not in asked or type(number) is not int or number in found:
            raise _unexpected()
        site = (
            client._settings.url
        )  # the library's own client; see the module docstring
        found[number] = [
            _submission(row, number, site) for row in _list(entry.get("submissions"))
        ]
        if number in empty and found[number]:
            raise _unexpected()  # "no submissions found" next to submissions
    if set(found) != set(asked):  # on the lab every assignment asked for was returned
        raise _unexpected()
    return {number: found[number] for number in asked}


# --- answer checks ------------------------------------------------------------------------------


def _unexpected() -> UnexpectedResponse:
    return UnexpectedResponse(messages.READ_ANSWER_INVALID)


def _is_id(value: object) -> bool:
    return type(value) is int and value > 0


def _same(value: object, expected: int) -> bool:
    return type(value) is int and value == expected


def _int(value: object, minimum: int | None = 0) -> int:
    if type(value) is not int or (minimum is not None and value < minimum):
        raise _unexpected()
    return value


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise _unexpected()
    return value


def _flag(value: object) -> bool:
    if type(value) is not int or value not in (0, 1):
        raise _unexpected()
    return value == 1


def _list(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise _unexpected()
    return value


def _no_submissions(warnings: list[Any], asked: list[int]) -> set[int]:
    """The assignments a "no submissions found" warning names. Any other warning, including
    code 1 for an assignment the account may not view, refuses the whole read (fail closed)."""
    named: set[int] = set()
    for warning in warnings:
        if not isinstance(warning, dict):
            raise _unexpected()
        item = warning.get("itemid")
        if (
            warning.get("warningcode") != NO_SUBMISSIONS_WARNING
            or type(item) is not int
        ):
            raise _unexpected()
        if item not in asked:
            raise _unexpected()
        named.add(item)
    return named


def _without_warnings(answer: Any, key: str) -> list[Any]:
    if not isinstance(answer, dict) or _list(answer.get("warnings")):
        raise _unexpected()
    return _list(answer.get(key))


def _assignment(row: Any, course_id: int) -> Assignment:
    if not isinstance(row, dict) or not _same(row.get("course"), course_id):
        raise _unexpected()
    description: str | None = None
    description_format: int | None = None
    if "intro" in row or "introformat" in row:  # both, or neither (Moodle hides both)
        description = _text(row.get("intro"))
        description_format = _int(row.get("introformat"))
    grade = _int(row.get("grade"), None)
    kind: GradingType = "points" if grade > 0 else "scale" if grade < 0 else "none"
    return Assignment(
        id=_int(row.get("id"), 1),
        cmid=_int(row.get("cmid"), 1),
        course_id=course_id,
        name=_text(row.get("name")),
        description=description,
        description_format=description_format,
        max_grade=grade,
        grading_type=kind,
        marking_workflow=_flag(row.get("markingworkflow")),
        team_submission=_flag(row.get("teamsubmission")),
        submission_types=_enabled_submission_types(_list(row.get("configs"))),
        marking_allocation=_optional_int(row.get("markingallocation")),
    )


def _optional_int(value: Any) -> int | None:
    # type() and not isinstance(): True is not a setting value.
    return value if type(value) is int else None


def _enabled_submission_types(configs: list[Any]) -> frozenset[str]:
    enabled: set[str] = set()
    for item in configs:
        if not isinstance(item, dict):
            raise _unexpected()
        plugin, subtype, name, value = (
            _text(item.get(key)) for key in ("plugin", "subtype", "name", "value")
        )
        if subtype == "assignsubmission" and name == "enabled" and value == "1":
            enabled.add(plugin)
    return frozenset(enabled)


def _submission(row: Any, assignment_id: int, site: str) -> Submission:
    if not isinstance(row, dict):
        raise _unexpected()
    online_text: OnlineText | None = None
    files: list[SubmittedFile] = []
    for plugin in _list(row.get("plugins")):
        if not isinstance(plugin, dict):
            raise _unexpected()
        kind = _text(plugin.get("type"))
        if kind == "onlinetext":
            online_text = _online_text(plugin.get("editorfields", []))
        elif kind == "file":
            files.extend(_files(plugin.get("fileareas", []), site))
    return Submission(
        assignment_id=assignment_id,
        user_id=_int(row.get("userid")),
        attempt_number=_int(row.get("attemptnumber")),
        status=_text(row.get("status")),
        group_id=_int(row.get("groupid")),
        time_modified=_int(row.get("timemodified")),
        grading_status=_text(row.get("gradingstatus")),
        online_text=online_text,
        files=tuple(files),
    )


def _online_text(fields: object) -> OnlineText | None:
    for field in _list(fields):
        if isinstance(field, dict) and field.get("name") == "onlinetext":
            return OnlineText(
                text=_text(field.get("text")), format=_int(field.get("format"))
            )
    return None


def _files(areas: object, site: str) -> list[SubmittedFile]:
    found: list[SubmittedFile] = []
    for area in _list(areas):
        if not isinstance(area, dict) or _text(area.get("area")) != "submission_files":
            continue
        for entry in _list(area.get("files", [])):
            if not isinstance(entry, dict):
                raise _unexpected()
            external = entry.get("isexternalfile", False)
            if not isinstance(external, bool):
                raise _unexpected()
            found.append(
                SubmittedFile(
                    name=_text(entry.get("filename")),
                    size=_int(entry.get("filesize")),
                    mimetype=_text(entry.get("mimetype")),
                    external=external,
                    path=None
                    if external
                    else _site_path(_text(entry.get("fileurl")), site),
                )
            )
    return found


def _site_path(url: str, site: str) -> str:
    """The part of `url` after the site address. Another host, scheme or port, a query, a
    fragment, or an empty, `.` or `..` part, also percent-encoded (`%2e%2e`, `%2f`), is refused:
    the token must only ever go to the site itself."""
    try:
        file_parts, site_parts = urlsplit(url), urlsplit(site)
        file_parts.port, site_parts.port  # noqa: B018  # raise on a malformed port
    except ValueError:
        raise _unexpected() from None
    base = site_parts.path.rstrip("/") + "/"
    if (
        (file_parts.scheme, file_parts.netloc) != (site_parts.scheme, site_parts.netloc)
        or file_parts.query
        or file_parts.fragment
        or not file_parts.path.startswith(base)
    ):
        raise _unexpected()
    relative = file_parts.path[len(base) :]
    if not is_site_relative_path(relative):  # the library's one path rule (client.py)
        raise _unexpected()
    return relative

"""GET /api/courses/{course}/flags/{flag}/matches: where two submissions match (FR-G-04; design §3.1,
§6.1; PRD C3.11, SEC-02).

For one similarity flag, the files and line ranges of each submission whose stored hashes the other one
shares. Only paths and line numbers are returned: the stored fingerprints hold hashes with their file
and line, never source text, and the answer holds neither text nor hashes. A flag is a prompt to look,
never a decision (PRD C3.11), and this answer changes nothing.

It has the course access check of every route here, so only a mentor or administrator of the launched
course can call it, and a flag of another course is 404 (both versions of a pair are of the same
assignment, so the first one's course is the pair's). It reads only, on a read-only connection. It is a
separate route, not part of the submission page, because a fingerprint can be 262,144 bytes and one
version can have many flags.

If a fingerprint of the pair is gone (kept for less time than the flag) or damaged, the answer is
`available: false`, never an empty list, so "could not look" is not read as "nothing matches". The answer
is cut at 20 files per side and 20 ranges per file, and a path at 200 characters, and says `truncated`.
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from typing import Any, Final, Literal, NoReturn, Protocol

from fastapi import Depends, FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from ..similarity.fingerprint import Fingerprint, FingerprintError, matched_lines
from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

Refusal = Literal["not_found"]
MAX_FILES: Final = 20  # per side
MAX_RANGES: Final = 20  # per file
MAX_PATH: Final = 200  # characters shown

# The flag with both fingerprints of its kind and method, only when its first version is of this course.
# A side with no `ok` fingerprint row comes back as NULL.
MATCHES: Final = (
    "SELECT f.kind, f.version_a, f.version_b, fa.fingerprint, fb.fingerprint "
    "FROM grading.similarity_flag f "
    "JOIN grading.submission_version v ON v.id = f.version_a "
    "LEFT JOIN grading.similarity_fingerprint fa ON fa.version_id = f.version_a "
    "AND fa.kind = f.kind AND fa.method_version = f.method_version AND fa.status = 'ok' "
    "LEFT JOIN grading.similarity_fingerprint fb ON fb.version_id = f.version_b "
    "AND fb.kind = f.kind AND fb.method_version = f.method_version AND fb.status = 'ok' "
    "WHERE f.id = %s AND v.site_id = %s AND v.moodle_course_id = %s"
)


class MatchesDown(Exception):
    """The database did not answer; its error text can hold the address."""


@dataclass(frozen=True)
class Side:
    version: uuid.UUID
    files: tuple[tuple[str, tuple[tuple[int, int], ...]], ...]


@dataclass(frozen=True)
class Matched:
    flag_id: uuid.UUID
    kind: str
    sides: tuple[Side, Side] | None  # None: a fingerprint is gone or damaged
    truncated: bool


class Matches(Protocol):
    def matches(self, access: CourseAccess, flag_id: uuid.UUID) -> Matched | Refusal:
        """The matched files and lines of the flag, say it is not found, or raise `MatchesDown`."""


def _side(
    version: uuid.UUID, mine: Fingerprint, other: Fingerprint
) -> tuple[Side, bool]:
    cut = False
    files = []
    ranges_by_file = sorted(matched_lines(mine, other).items())
    if len(ranges_by_file) > MAX_FILES:
        cut = True
    for path, ranges in ranges_by_file[:MAX_FILES]:
        if len(ranges) > MAX_RANGES:
            cut = True
        if len(path) > MAX_PATH:
            cut = True
        files.append((path[:MAX_PATH], tuple(ranges[:MAX_RANGES])))
    return Side(version, tuple(files)), cut


def compare_sides(
    version_a: uuid.UUID, value_a: object, version_b: uuid.UUID, value_b: object
) -> tuple[tuple[Side, Side], bool] | None:
    """Each side's matched files and lines, and whether anything was cut; None when a stored
    fingerprint is missing or not shaped like one."""
    try:
        first = Fingerprint.from_json(value_a)
        second = Fingerprint.from_json(value_b)
    except FingerprintError:
        return None
    side_a, cut_a = _side(version_a, first, second)
    side_b, cut_b = _side(version_b, second, first)
    return (side_a, side_b), cut_a or cut_b


def read_matches(
    conn: Any, access: CourseAccess, flag_id: uuid.UUID
) -> Matched | Refusal:
    course = access.course
    row = conn.execute(
        MATCHES, (flag_id, course.site_id, course.moodle_course_id)
    ).fetchone()
    if row is None:
        return "not_found"
    kind, version_a, version_b, value_a, value_b = row
    compared = compare_sides(version_a, value_a, version_b, value_b)
    if compared is None:
        return Matched(flag_id, kind, None, False)
    sides, truncated = compared
    return Matched(flag_id, kind, sides, truncated)


def _down(error: Exception) -> NoReturn:
    log.warning(
        "flag matches unavailable",
        extra={"action": "flag.matches", "error_type": type(error).__name__},
    )
    raise MatchesDown() from None


class PostgresMatches:
    """One short read-only connection per request, with a statement timeout."""

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url, self._timeout = url, timeout_seconds

    def matches(self, access: CourseAccess, flag_id: uuid.UUID) -> Matched | Refusal:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c default_transaction_read_only=on -c statement_timeout={ms}",
            ) as conn:
                return read_matches(conn, access, flag_id)
        except Exception as error:  # noqa: BLE001 - the driver's text is not passed on
            _down(error)


def _body(found: Matched) -> dict[str, Any]:
    return {
        "flag": str(found.flag_id),
        "kind": found.kind,
        "available": found.sides is not None,
        "truncated": found.truncated,
        "sides": [
            {
                "version": str(side.version),
                "files": [
                    {"path": path, "ranges": [list(r) for r in ranges]}
                    for path, ranges in side.files
                ],
            }
            for side in (found.sides or ())
        ],
    }


def add_matches_route(app: FastAPI, store: Matches | None) -> None:
    access = app.state.require_course_access

    @app.get("/api/courses/{course}/flags/{flag}/matches")
    def matches(flag: str, checked: CourseAccess = Depends(access)) -> Any:
        if store is None:
            raise refused(503, "database_not_configured")
        try:
            flag_id = uuid.UUID(flag)
        except ValueError:
            raise refused(404, "flag_not_found") from None
        try:
            outcome = store.matches(checked, flag_id)
        except MatchesDown:
            raise refused(503, "database_unavailable") from None
        if isinstance(outcome, str):
            raise refused(404, "flag_not_found")
        return JSONResponse(
            jsonable_encoder(_body(outcome)), headers={"Cache-Control": "no-store"}
        )

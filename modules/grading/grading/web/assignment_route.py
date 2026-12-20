"""The course's assignments and the mentor's one-time confirmation of each (FR-G-01; design §4.1,
§6.1; Q71; PRD SEC-02, SEC-09, OPS-06).

Moodle does not give the service account an assignment's B1 `idnumber`, so the fetch grades an
assignment only once a mentor has confirmed which B1 assignment its `cmid` is (guide, #186). These
routes give the confirmation page what it needs:

* `GET /api/courses/{course}/assignments`: the course's assignments as the last fetch saw them
  (`grading.course_assignment`; the web service never calls Moodle), each with its confirmed B1
  `idnumber` and when, if there is one. Never who confirmed it (an LTI `sub`).
* `POST /api/courses/{course}/assignments/{cmid}/confirm` with `{"b1_idnumber": "..."}`: stores
  the pair in `grading.assignment_key` with one `assignment.confirm` audit entry (ids only), in one
  transaction. A confirmation is one-time: an assignment already confirmed, or an `idnumber`
  already given to another assignment of the course, is refused, and nothing is changed. The
  `idnumber` must have the B1 form (B1.2 rule 6). The list of the course's B1 assignments comes to
  the page from Studio, not through this service, so the pair is checked here for its form only.

**Undo** (an administrator, with the database owner's account; the application role never deletes
a pair): `DELETE FROM grading.assignment_key WHERE site_id = '<site>' AND moodle_course_id = <id>
AND cmid = <cmid>;`. Versions already fetched keep the `idnumber` they were stored with.
"""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Literal, NoReturn, Protocol

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from audit_log import AuditEntry, record

from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

# PRD B1.2 rule 6: the same pattern as `$defs/identifier` in contracts/course-package.v1.schema.json
# (a test compares them). Moodle's idnumber field holds at most 100 characters.
IDNUMBER: Final = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
IDNUMBER_MAX_CHARS: Final = 100
BODY_MAX_BYTES: Final = 1024
# B4 and the migration: a cmid is a positive bigint.
_CMID: Final = re.compile(r"[1-9][0-9]{0,18}")
Outcome = Literal["confirmed", "not_found", "already_confirmed", "idnumber_taken"]
REFUSALS: Final[dict[str, tuple[int, str]]] = {
    "not_found": (404, "assignment_not_found"),
    "already_confirmed": (409, "assignment_already_confirmed"),
    "idnumber_taken": (409, "idnumber_already_confirmed"),
}


class AssignmentsDown(Exception):
    """The database did not answer; nothing was stored. Its text can hold the address."""


@dataclass(frozen=True)
class CourseAssignment:
    cmid: int
    name: str
    status: str
    max_grade: int
    criteria: int | None
    seen_at: datetime
    b1_idnumber: str | None
    confirmed_at: datetime | None


class Assignments(Protocol):
    def list(self, access: CourseAccess) -> list[CourseAssignment]: ...

    def confirm(self, access: CourseAccess, cmid: int, idnumber: str) -> Outcome:
        """Store the pair and its audit entry together, or raise `AssignmentsDown`."""
        ...


_LIST: Final = (
    "SELECT a.cmid, a.name, a.status, a.max_grade, a.criteria, a.seen_at, "
    "k.b1_idnumber, k.confirmed_at FROM grading.course_assignment a "
    "LEFT JOIN grading.assignment_key k ON k.site_id = a.site_id "
    "AND k.moodle_course_id = a.moodle_course_id AND k.cmid = a.cmid "
    "WHERE a.site_id = %s AND a.moodle_course_id = %s ORDER BY a.cmid"
)


def audit_entry(access: CourseAccess, cmid: int, idnumber: str) -> AuditEntry:
    """Who confirmed what, where: ids only (OPS-06). The idnumber is course structure."""
    who = access.principal
    return AuditEntry(
        module="grading",
        actor=who.sub,
        action="assignment.confirm",
        iss=who.iss,
        lti_context_id=who.context_id,
        object_ids={
            "site": access.course.site_id,
            "course": access.course.moodle_course_id,
            "cmid": cmid,
            "b1_idnumber": idnumber,
        },
    )


def confirm_pair(
    database: Any, access: CourseAccess, cmid: int, idnumber: str
) -> Outcome:
    """In the caller's transaction. A course-wide advisory lock orders confirmations of one course,
    so two at once cannot both pass the checks below; the unique keys are the second guard."""
    site, course = access.course.site_id, access.course.moodle_course_id
    database.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"grading.assignment_key:{site}:{course}",),
    )
    seen = database.execute(
        "SELECT 1 FROM grading.course_assignment WHERE site_id = %s AND "
        "moodle_course_id = %s AND cmid = %s",
        (site, course, cmid),
    ).fetchone()
    if seen is None:
        return "not_found"
    taken = database.execute(
        "SELECT cmid FROM grading.assignment_key WHERE site_id = %s AND "
        "moodle_course_id = %s AND (cmid = %s OR b1_idnumber = %s)",
        (site, course, cmid, idnumber),
    ).fetchall()
    if any(int(row[0]) == cmid for row in taken):
        return "already_confirmed"
    if taken:
        return "idnumber_taken"
    database.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES (%s, %s, %s, %s, %s)",
        (site, course, cmid, idnumber, access.principal.sub),
    )
    record(database, audit_entry(access, cmid, idnumber))
    return "confirmed"


class PostgresAssignments:
    """One short connection per request, with a statement timeout."""

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url, self._timeout = url, timeout_seconds

    def _connect(self, *, read_only: bool) -> Any:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        options = f"-c statement_timeout={ms}"
        if read_only:
            options = f"-c default_transaction_read_only=on {options}"
        return psycopg.connect(
            self._url,
            autocommit=True,
            connect_timeout=max(1, math.ceil(self._timeout)),
            options=options,
        )

    def list(self, access: CourseAccess) -> list[CourseAssignment]:
        course = access.course
        try:
            with self._connect(read_only=True) as conn:
                rows = conn.execute(
                    _LIST, (course.site_id, course.moodle_course_id)
                ).fetchall()
        except Exception as error:  # noqa: BLE001 - driver text can contain the DB address
            _down("assignment.list", error)
        return [CourseAssignment(*row) for row in rows]

    def confirm(self, access: CourseAccess, cmid: int, idnumber: str) -> Outcome:
        try:
            with self._connect(read_only=False) as conn:
                with conn.transaction():  # the pair and its audit entry, or neither
                    return confirm_pair(conn, access, cmid, idnumber)
        except Exception as error:  # noqa: BLE001 - driver or audit text is not passed on
            _down("assignment.confirm", error)


def _down(action: str, error: Exception) -> NoReturn:
    log.warning(
        "assignments unavailable",
        extra={"action": action, "error_type": type(error).__name__},
    )
    raise AssignmentsDown() from None


def parse_idnumber(raw: bytes) -> str:
    """The body's `b1_idnumber`, or `AccessRefused`; what was sent is never repeated back."""
    if len(raw) > BODY_MAX_BYTES:
        raise refused(400, "bad_idnumber")
    try:
        body = json.loads(raw or b"{}")
    except ValueError:  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise refused(400, "bad_idnumber") from None
    value = body.get("b1_idnumber") if isinstance(body, dict) else None
    if (
        not isinstance(value, str)
        or len(value) > IDNUMBER_MAX_CHARS
        or not IDNUMBER.fullmatch(value)
    ):
        raise refused(400, "bad_idnumber")
    return value


def _view(a: CourseAssignment) -> dict[str, Any]:
    return {
        "cmid": a.cmid,
        "name": a.name,
        "status": a.status,
        "max_grade": a.max_grade,
        "criteria": a.criteria,
        "seen_at": a.seen_at,
        "confirmed": None
        if a.b1_idnumber is None
        else {"b1_idnumber": a.b1_idnumber, "confirmed_at": a.confirmed_at},
    }


def add_assignment_routes(app: FastAPI, assignments: Assignments | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    def store() -> Assignments:
        if assignments is None:
            raise refused(503, "database_not_configured")
        return assignments

    @app.get("/api/courses/{course}/assignments")
    def assignment_list(checked: CourseAccess = Depends(access)) -> Any:
        try:
            found = store().list(checked)
        except AssignmentsDown:
            raise refused(503, "database_unavailable") from None
        return JSONResponse(
            jsonable_encoder({"assignments": [_view(a) for a in found]}),
            headers={"Cache-Control": "no-store"},
        )

    @app.post(
        "/api/courses/{course}/assignments/{cmid}/confirm",
        dependencies=[Depends(csrf)],
    )
    async def confirm(
        cmid: str, request: Request, checked: CourseAccess = Depends(access)
    ) -> Any:
        if not _CMID.fullmatch(cmid):
            raise refused(404, "assignment_not_found")
        idnumber = parse_idnumber(await request.body())
        try:
            # The database call blocks: off the event loop, like FastAPI's own sync routes.
            outcome = await run_in_threadpool(
                store().confirm, checked, int(cmid), idnumber
            )
        except AssignmentsDown:
            raise refused(503, "database_unavailable") from None
        if outcome != "confirmed":
            status, code = REFUSALS[outcome]
            raise refused(status, code)
        return JSONResponse(
            {"cmid": int(cmid), "b1_idnumber": idnumber, "status": "confirmed"},
            headers={"Cache-Control": "no-store"},
        )

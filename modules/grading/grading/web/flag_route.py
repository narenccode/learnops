"""POST /api/courses/{course}/flags/{flag}/acknowledge: a mentor acknowledges a similarity flag
(FR-G-04; design §3.1, §6.1, §6.4; PRD C3.11, SEC-02, SEC-09, OPS-06).

A flag is an indicator for the mentor to look at, never a plagiarism decision (PRD C3.11). The
acknowledgement records that a mentor looked at it: who (the LTI `sub`) and when, once. It changes
nothing else: the flag stays shown, and no draft, decision or grade moves. The route has course access
and the CSRF check, so only a mentor or administrator of the launched course can call it, and a flag
of another course is 404 (both versions of a pair are of the same assignment, so the first one's course
is the pair's). The acknowledgement and its audit entry are saved together, or neither. A failure is
logged by its class name only.

**Undo** (an administrator, with the database owner's account; the application role cannot clear it):
`UPDATE grading.similarity_flag SET acknowledged_by = NULL, acknowledged_at = NULL WHERE id = '<flag>';`
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Literal, Protocol

from fastapi import Depends, FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

Refusal = Literal["not_found", "already_acknowledged"]
REFUSALS: Final[dict[str, tuple[int, str]]] = {
    "not_found": (404, "flag_not_found"),
    "already_acknowledged": (409, "flag_already_acknowledged"),
}

# The flag, locked, only when its first version is of this course.
FLAG: Final = (
    "SELECT f.acknowledged_at FROM grading.similarity_flag f "
    "JOIN grading.submission_version v ON v.id = f.version_a "
    "WHERE f.id = %s AND v.site_id = %s AND v.moodle_course_id = %s FOR UPDATE OF f"
)
ACKNOWLEDGE: Final = (
    "UPDATE grading.similarity_flag SET acknowledged_by = %s, acknowledged_at = now() "
    "WHERE id = %s RETURNING acknowledged_at"
)


class FlagsDown(Exception):
    """Nothing was saved. No database text is kept: it can hold the address."""


@dataclass(frozen=True)
class Acknowledged:
    flag_id: uuid.UUID
    at: datetime


class Flags(Protocol):
    def acknowledge(
        self, access: CourseAccess, flag_id: uuid.UUID
    ) -> Acknowledged | Refusal:
        """Record the acknowledgement and its audit entry together, say why not, or raise
        `FlagsDown`."""


def audit_entry(access: CourseAccess, flag_id: uuid.UUID) -> AuditEntry:
    """Who, where and which flag: ids only (OPS-06)."""
    who = access.principal
    return AuditEntry(
        module="grading",
        actor=who.sub,
        action="flag.acknowledge",
        iss=who.iss,
        lti_context_id=who.context_id,
        object_ids={
            "flag": str(flag_id),
            "site": access.course.site_id,
            "course": access.course.moodle_course_id,
        },
    )


def acknowledge_flag(
    conn: Any, access: CourseAccess, flag_id: uuid.UUID
) -> Acknowledged | Refusal:
    """Inside the caller's transaction: the row lock makes a second click wait, then see it done."""
    course = access.course
    row = conn.execute(
        FLAG, (flag_id, course.site_id, course.moodle_course_id)
    ).fetchone()
    if row is None:
        return "not_found"
    if row[0] is not None:
        return "already_acknowledged"
    (at,) = conn.execute(ACKNOWLEDGE, (access.principal.sub, flag_id)).fetchone()
    record(conn, audit_entry(access, flag_id))
    return Acknowledged(flag_id, at)


class PostgresFlags:
    """One short read-write connection per request, with a statement timeout."""

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url, self._timeout = url, timeout_seconds

    def acknowledge(
        self, access: CourseAccess, flag_id: uuid.UUID
    ) -> Acknowledged | Refusal:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c statement_timeout={ms}",
            ) as conn:
                with conn.transaction():
                    return acknowledge_flag(conn, access, flag_id)
        except Exception as error:  # noqa: BLE001 - the driver's or the audit's text is not passed on
            log.warning(
                "flag not acknowledged",
                extra={
                    "action": "flag.acknowledge",
                    "error_type": type(error).__name__,
                },
            )
            raise FlagsDown() from None


def add_flag_route(app: FastAPI, flags: Flags | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.post(
        "/api/courses/{course}/flags/{flag}/acknowledge",
        dependencies=[Depends(csrf)],
    )
    def acknowledge(flag: str, checked: CourseAccess = Depends(access)) -> Any:
        if flags is None:
            raise refused(503, "database_not_configured")
        try:
            flag_id = uuid.UUID(flag)
        except ValueError:
            raise refused(404, "flag_not_found") from None
        try:
            outcome = flags.acknowledge(checked, flag_id)
        except FlagsDown:
            raise refused(503, "database_unavailable") from None
        if isinstance(outcome, str):
            status, code = REFUSALS[outcome]
            raise refused(status, code)
        return JSONResponse(
            jsonable_encoder(
                {"flag": str(outcome.flag_id), "acknowledged_at": outcome.at}
            ),
            headers={"Cache-Control": "no-store"},
        )

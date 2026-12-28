"""POST /api/courses/{course}/submissions/{version}/redraft: a mentor asks for a new draft of one
submission version (FR-G-03, FR-G-05; design §6.1, §6.4; PRD SEC-02, SEC-09, OPS-06).

Owner's proposals (the design says only "queues check and draft jobs for a new run"):
- Allowed while the version is `drafted`, `in_review` or `approved`: never once a write is queued or
  done, or for a stale version (FR-G-08). Anything else is refused with nothing changed.
- The draft set the review view shows is marked `discarded` (reason `redraft`). Its drafts and the
  mentor's approval events stay as they are, in history (approvals are append-only); the view stops
  showing them, so no decision on the old drafts can be written.
- A new check run copies the results of the check run that draft used, with their original times, so
  retention deletes them when it would have (PRD C3.5). The demo link is not tested again: it is kept
  only in the finished job's payload, which retention empties (Q72). A new fetch re-tests it.
- The version goes back to `checked` and one `draft` job is queued for the new check run (a new
  idempotency key, so it is never taken for the earlier draft).
All of it and one `redraft` audit entry are saved in one transaction, under the version's row lock, or
none of it. A failure is logged by its class name only.

**Undo:** none is needed for the history (nothing is deleted). To stop the new draft before it runs,
cancel its job (`POST /api/courses/{course}/jobs/{id}/cancel`); the version then waits, without a
draft set, until the next redraft or fetch.
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from typing import Any, Final, Literal, Protocol

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from ..jobs.draft_job import queue_draft
from ..jobs.queue import QueueSettings
from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

REDRAFTABLE: Final = ("drafted", "in_review", "approved")
Refusal = Literal["not_found", "not_redraftable"]
REFUSALS: Final[dict[str, tuple[int, str]]] = {
    "not_found": (404, "submission_not_found"),
    "not_redraftable": (409, "redraft_not_allowed"),
}

VERSION: Final = (
    "SELECT state FROM grading.submission_version "
    "WHERE id = %s AND site_id = %s AND moodle_course_id = %s FOR UPDATE"
)
# The set the review view shows: the latest one that is not discarded.
SHOWN: Final = (
    "SELECT id, check_run_id FROM grading.draft_set WHERE version_id = %s "
    "AND status <> 'discarded' ORDER BY created_at DESC LIMIT 1"
)
DISCARD: Final = "UPDATE grading.draft_set SET status = 'discarded', reason_code = 'redraft' WHERE id = %s"
NEW_RUN: Final = "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id"
COPY: Final = (
    "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, result, "
    "reason_code, evidence, learner_originated, duration_ms, created_at) "
    "SELECT %s, check_key, check_name, check_arg, result, reason_code, evidence, "
    "learner_originated, duration_ms, created_at FROM grading.submission_check "
    "WHERE check_run_id = %s"
)
CHECKED: Final = "UPDATE grading.submission_version SET state = 'checked' WHERE id = %s"


class RedraftsDown(Exception):
    """Nothing was saved. No database text is kept: it can hold the address."""


@dataclass(frozen=True)
class Redrafted:
    version_id: uuid.UUID
    job_id: uuid.UUID
    check_run_id: uuid.UUID
    discarded: uuid.UUID | None


class Redrafts(Protocol):
    def redraft(
        self, access: CourseAccess, version_id: uuid.UUID
    ) -> Redrafted | Refusal:
        """Discard, copy, queue and audit together, say why not, or raise `RedraftsDown`."""


def audit_entry(access: CourseAccess, done: Redrafted) -> AuditEntry:
    """Who, where, and which version, sets and job: ids only (OPS-06)."""
    who = access.principal
    ids: dict[str, str | int] = {
        "version": str(done.version_id),
        "site": access.course.site_id,
        "course": access.course.moodle_course_id,
        "job": str(done.job_id),
        "check_run": str(done.check_run_id),
    }
    if done.discarded is not None:
        ids["discarded"] = str(done.discarded)
    return AuditEntry(
        module="grading",
        actor=who.sub,
        action="redraft",
        iss=who.iss,
        lti_context_id=who.context_id,
        object_ids=ids,
    )


def redraft_version(
    conn: Any, settings: QueueSettings, access: CourseAccess, version_id: uuid.UUID
) -> Redrafted | Refusal:
    """Inside the caller's transaction; the row lock makes a second click wait, then be refused."""
    course = access.course
    row = conn.execute(
        VERSION, (version_id, course.site_id, course.moodle_course_id)
    ).fetchone()
    if row is None:
        return "not_found"
    if row[0] not in REDRAFTABLE:
        return "not_redraftable"
    shown = conn.execute(SHOWN, (version_id,)).fetchone()
    discarded, earlier_run = (shown[0], shown[1]) if shown else (None, None)
    if discarded is not None:
        conn.execute(DISCARD, (discarded,))
    (run,) = conn.execute(NEW_RUN, (version_id,)).fetchone()
    if earlier_run is not None:
        conn.execute(COPY, (run, earlier_run))
    conn.execute(CHECKED, (version_id,))
    job = queue_draft(
        conn,
        settings,
        uuid.uuid4(),
        course.site_id,
        course.moodle_course_id,
        version_id,
        run,
    )
    done = Redrafted(version_id, job.id, run, discarded)
    record(conn, audit_entry(access, done))
    return done


class PostgresRedrafts:
    """One short read-write connection per request, with a statement timeout."""

    def __init__(
        self, url: str, timeout_seconds: float, settings: QueueSettings
    ) -> None:
        self._url, self._timeout, self._settings = url, timeout_seconds, settings

    def redraft(
        self, access: CourseAccess, version_id: uuid.UUID
    ) -> Redrafted | Refusal:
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
                    return redraft_version(conn, self._settings, access, version_id)
        except Exception as error:  # noqa: BLE001 - the driver's or the audit's text is not passed on
            log.warning(
                "redraft not queued",
                extra={"action": "redraft", "error_type": type(error).__name__},
            )
            raise RedraftsDown() from None


def add_redraft_route(app: FastAPI, redrafts: Redrafts | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.post(
        "/api/courses/{course}/submissions/{version}/redraft",
        status_code=202,
        dependencies=[Depends(csrf)],
    )
    def redraft(version: str, checked: CourseAccess = Depends(access)) -> Any:
        if redrafts is None:
            raise refused(503, "database_not_configured")
        try:
            version_id = uuid.UUID(version)
        except ValueError:
            raise refused(404, "submission_not_found") from None
        try:
            outcome = redrafts.redraft(checked, version_id)
        except RedraftsDown:
            raise refused(503, "database_unavailable") from None
        if isinstance(outcome, str):
            status, code = REFUSALS[outcome]
            raise refused(status, code)
        return JSONResponse(
            {
                "version": str(outcome.version_id),
                "job": str(outcome.job_id),
                "check_run": str(outcome.check_run_id),
            },
            status_code=202,
            headers={"Cache-Control": "no-store"},
        )

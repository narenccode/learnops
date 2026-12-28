"""POST /api/courses/{course}/write-attempts/{attempt}/retry: a mentor asks for a failed or unknown
write to be sent again (FR-G-06; design §6.1, §10.1; PRD C3.8, SEC-02, SEC-09, OPS-06, OPS-10).

LearnOps never writes a grade again by itself (B4 R8, R11): a retry happens only when a mentor asks.
The route never calls Moodle (OPS-10). It queues one `write` job for a **new attempt**, with its own
key (the approval's key plus `:r<n>`), and the write worker runs every precondition of design §10.1
again before its one call. So a write that did reach Moodle is not sent twice: precondition 13 finds
the grade already there and refuses (`REFUSED_ALREADY_GRADED`), and B4 R3 refuses a locked grade.

Only the version's latest attempt can be retried, and only when it ended `refused`, or `unknown` with
anything but `needs_mentor_confirmation` (Moodle already holds the intended values: the mentor confirms
that one, B4 R14, never resends it). A `written`, `mismatch` or `conflict` attempt is not retried: the
mentor checks that learner in Moodle. The approvals must be the ones the attempt was for: changed
approvals are written through `POST /write`, not as a retry. The version row is locked while this is
decided, so two clicks queue one job (the second gets the same job back). The job, the version's
`write_queued` state and one `write.retry` audit entry (ids only) are saved together, or none.

**Undo:** cancel the queued job from the status page before it runs; once sent, a grade is undone in
Moodle by hand (design §10.1, "Undo").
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

from ..jobs.queue import JobQueue, JobRequest, QueueSettings
from ..jobs.write_job import NotWritable, approved_version, attempt_key, base_key
from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

Refusal = Literal[
    "not_found", "superseded", "not_retryable", "stale", "approvals_changed"
]
REFUSALS: Final[dict[str, tuple[int, str]]] = {
    "not_found": (404, "write_attempt_not_found"),
    "superseded": (409, "write_attempt_superseded"),
    "not_retryable": (409, "write_not_retryable"),
    "stale": (409, "version_stale"),
    "approvals_changed": (409, "write_approvals_changed"),
}
# A refused write sent nothing; an unknown one is resent only as a new, fully checked attempt.
RETRYABLE: Final = frozenset({"refused", "unknown"})
CONFIRM_INSTEAD: Final = "needs_mentor_confirmation"

# The attempt, with its version locked, only when the version is of this course.
ATTEMPT: Final = (
    "SELECT a.status, a.error_code, a.idempotency_key, v.id, v.state "
    "FROM grading.write_attempt a JOIN grading.submission_version v ON v.id = a.version_id "
    "WHERE a.id = %s AND v.site_id = %s AND v.moodle_course_id = %s FOR UPDATE OF v"
)
LATEST: Final = (
    "SELECT id FROM grading.write_attempt WHERE version_id = %s "
    "ORDER BY created_at DESC, id DESC LIMIT 1"
)
# Attempts of this approval so far: the first and every retry (the next retry's number).
SO_FAR: Final = (
    "SELECT count(*) FROM grading.write_attempt WHERE version_id = %s "
    "AND (idempotency_key = %s OR starts_with(idempotency_key, %s))"
)


class RetriesDown(Exception):
    """Nothing was queued and nothing audited. No database text is kept: it can hold the address."""


@dataclass(frozen=True)
class Retried:
    attempt_id: uuid.UUID
    job_id: uuid.UUID
    retry: int


class Retries(Protocol):
    def retry(self, access: CourseAccess, attempt_id: uuid.UUID) -> Retried | Refusal:
        """Queue the retry and audit it together, say why not, or raise `RetriesDown`."""


def audit_entry(access: CourseAccess, retried: Retried) -> AuditEntry:
    """Who asked, where, for which attempt, and the job: ids only (OPS-06)."""
    who = access.principal
    return AuditEntry(
        module="grading",
        actor=who.sub,
        action="write.retry",
        iss=who.iss,
        lti_context_id=who.context_id,
        object_ids={
            "attempt": str(retried.attempt_id),
            "job": str(retried.job_id),
            "retry": retried.retry,
            "site": access.course.site_id,
            "course": access.course.moodle_course_id,
        },
    )


def retry_write(
    conn: Any, settings: QueueSettings, access: CourseAccess, attempt_id: uuid.UUID
) -> Retried | Refusal:
    """In the caller's transaction: decide under the version's row lock, then queue and audit."""
    course = access.course
    row = conn.execute(
        ATTEMPT, (attempt_id, course.site_id, course.moodle_course_id)
    ).fetchone()
    if row is None:
        return "not_found"
    status, error_code, key, version_id, state = row
    if conn.execute(LATEST, (version_id,)).fetchone()[0] != attempt_id:
        return "superseded"
    if status not in RETRYABLE or error_code == CONFIRM_INSTEAD:
        return "not_retryable"
    if state == "stale":
        return "stale"
    base = base_key(key)
    try:
        if approved_version(conn, version_id).key != base:
            return "approvals_changed"
    except NotWritable:
        return "approvals_changed"
    (so_far,) = conn.execute(SO_FAR, (version_id, base, f"{base}:r")).fetchone()
    retry = int(so_far)
    job = JobQueue(conn, settings).enqueue(
        JobRequest(
            run_id=uuid.uuid4(),
            type="write",
            site_id=course.site_id,
            moodle_course_id=course.moodle_course_id,
            idempotency_key=attempt_key(base, retry),  # a second click finds this job
            payload={"retry": retry},
            version_id=version_id,
            requested_by=access.principal.sub,
        )
    )
    conn.execute(
        "UPDATE grading.submission_version SET state = 'write_queued' WHERE id = %s",
        (version_id,),
    )
    retried = Retried(attempt_id, job.id, retry)
    record(conn, audit_entry(access, retried))
    return retried


class PostgresRetries:
    """One short read-write connection per request, with a statement timeout."""

    def __init__(
        self, url: str, timeout_seconds: float, settings: QueueSettings
    ) -> None:
        self._url, self._timeout, self._settings = url, timeout_seconds, settings

    def retry(self, access: CourseAccess, attempt_id: uuid.UUID) -> Retried | Refusal:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c statement_timeout={ms}",
            ) as conn:
                with conn.transaction():  # the job, the state and the audit entry, or none
                    return retry_write(conn, self._settings, access, attempt_id)
        except Exception as error:  # noqa: BLE001 - the driver's or the audit's text is not passed on
            log.warning(
                "write retry not queued",
                extra={"action": "write.retry", "error_type": type(error).__name__},
            )
            raise RetriesDown() from None


def add_retry_route(app: FastAPI, retries: Retries | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.post(
        "/api/courses/{course}/write-attempts/{attempt}/retry",
        status_code=202,
        dependencies=[Depends(csrf)],
    )
    def retry(attempt: str, checked: CourseAccess = Depends(access)) -> Any:
        if retries is None:
            raise refused(503, "database_not_configured")
        try:
            attempt_id = uuid.UUID(attempt)
        except ValueError:
            raise refused(404, "write_attempt_not_found") from None
        try:
            outcome = retries.retry(checked, attempt_id)
        except RetriesDown:
            raise refused(503, "database_unavailable") from None
        if isinstance(outcome, str):
            raise refused(*REFUSALS[outcome])
        return JSONResponse(
            {
                "attempt": str(outcome.attempt_id),
                "job": str(outcome.job_id),
                "retry": outcome.retry,
            },
            status_code=202,
            headers={"Cache-Control": "no-store"},
        )

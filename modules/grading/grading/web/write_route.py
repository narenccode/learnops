"""POST /api/courses/{course}/write: a mentor asks for the course's approved grades to be written
(FR-G-06; design §6.1, §10.1; PRD SEC-02, SEC-09, OPS-06, OPS-10).

The route has course access and the CSRF check, so only a mentor or administrator of the launched
course, from the tool's own page, can call it. It never sends a grade and never calls Moodle (OPS-10):
it queues one `write` job per version of the course that is fully approved and not stale, with the
command's own functions (`jobs/write_queue.py`), and the write worker checks every precondition again,
Moodle's included, just before its one call. Nothing is ever released (PRD A7 rule 5).

Each version is locked while it is assessed and queued, so a decision saved at the same moment (the
decision routes lock the same row) either comes first and is seen, or waits until the job is queued;
the worker then reads the approvals again. The same approval is never queued twice (the job's key is
the write attempt's key). The jobs and one audit entry (`write.queue`, ids and counts only) are saved
in one transaction, or neither. A failure is logged by its class name only.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Protocol

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from ..jobs.queue import JobQueue, QueueSettings
from ..jobs.write_job import NotWritable, approved_version
from ..jobs.write_queue import candidates, queue_write
from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")
# Not yet approved: on its way through review, not a refusal (as `grading write`).
WAITING = frozenset({"not_approved", "no_draft"})


class WritesDown(Exception):
    """Nothing was queued and nothing audited. No database text is kept: it can hold the address."""


@dataclass(frozen=True)
class WriteRun:
    run_id: uuid.UUID
    jobs: list[uuid.UUID] = field(default_factory=list)
    waiting: int = 0
    done: int = 0  # this approval was already queued or written
    refused: dict[str, int] = field(default_factory=dict)  # precondition code: count


class Writes(Protocol):
    def queue(self, access: CourseAccess) -> WriteRun:
        """Queue the course's approved versions and audit the request together, or raise
        `WritesDown`."""


def audit_entry(access: CourseAccess, run: WriteRun) -> AuditEntry:
    """Who asked, where, and how many jobs: ids and counts only (OPS-06)."""
    who = access.principal
    return AuditEntry(
        module="grading",
        actor=who.sub,
        action="write.queue",
        iss=who.iss,
        lti_context_id=who.context_id,
        object_ids={
            "run": str(run.run_id),
            "site": access.course.site_id,
            "course": access.course.moodle_course_id,
            "jobs": len(run.jobs),
        },
    )


def queue_course_writes(
    database: Any, settings: QueueSettings, access: CourseAccess
) -> WriteRun:
    """In the caller's transaction: assess each candidate under its row lock, queue the ready ones."""
    site, course = access.course.site_id, access.course.moodle_course_id
    run_id, queue = uuid.uuid4(), JobQueue(database, settings)
    jobs: list[uuid.UUID] = []
    waiting = done = 0
    refusals: Counter[str] = Counter()
    for version, _learner in candidates(database, site, course):
        locked = database.execute(
            "SELECT state FROM grading.submission_version WHERE id = %s FOR UPDATE",
            (version,),
        ).fetchone()
        if (
            locked is None or locked[0] == "stale"
        ):  # marked stale since the list was read
            continue
        try:
            approved = approved_version(database, version)
        except NotWritable as reason:
            if reason.code in WAITING:
                waiting += 1
            else:
                refusals[reason.code] += 1
            continue
        job_id = queue_write(
            queue, database, run_id, approved, site, course, access.principal.sub
        )
        if job_id is None:
            done += 1
        else:
            jobs.append(job_id)
    return WriteRun(run_id, jobs, waiting, done, dict(sorted(refusals.items())))


class PostgresWrites:
    """One short read-write connection per request, with a statement timeout."""

    def __init__(
        self, url: str, timeout_seconds: float, settings: QueueSettings
    ) -> None:
        self._url, self._timeout, self._settings = url, timeout_seconds, settings

    def queue(self, access: CourseAccess) -> WriteRun:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c statement_timeout={ms}",
            ) as conn:
                with conn.transaction():  # the jobs and their audit entry, or neither
                    run = queue_course_writes(conn, self._settings, access)
                    record(conn, audit_entry(access, run))
        except Exception as error:  # noqa: BLE001 - the driver's or the audit's text is not passed on
            log.warning(
                "writes not queued",
                extra={"action": "write.queue", "error_type": type(error).__name__},
            )
            raise WritesDown() from None
        return run


def add_write_route(app: FastAPI, writes: Writes | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.post(
        "/api/courses/{course}/write", status_code=202, dependencies=[Depends(csrf)]
    )
    def write(checked: CourseAccess = Depends(access)) -> Any:
        if writes is None:
            raise refused(503, "database_not_configured")
        try:
            run = writes.queue(checked)
        except WritesDown:
            raise refused(503, "database_unavailable") from None
        return JSONResponse(
            {
                "run": str(run.run_id),
                "queued": len(run.jobs),
                "jobs": [str(job) for job in run.jobs],
                "waiting": run.waiting,
                "already_queued": run.done,
                "refused": run.refused,
            },
            status_code=202,
            headers={"Cache-Control": "no-store"},
        )

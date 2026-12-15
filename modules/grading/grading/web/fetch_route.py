"""POST /api/courses/{course}/fetch: a mentor asks for a fetch of their course (FR-G-01; design §6.1,
§6.4; PRD SEC-02, SEC-09, OPS-06).

The route has course access and the CSRF check (#411), so only a mentor or administrator of the
launched course, from the tool's own page, can call it. It queues a `fetch` job for the course's site
and Moodle course id, both from `shared.course_link`, never from the request. The key is one per
course and hour (`fetch_key`, the same as `grading fetch`), so a double click, or a mentor and the
command in the same hour, get the job already queued. Each request is audited as `fetch` in the same
transaction as the queuing: neither is saved without the other. The fetch worker runs the job.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from ..jobs.fetch_job import fetch_key
from ..jobs.queue import JobQueue, JobRequest, QueueSettings
from .course_access import CourseAccess, refused


class FetchesDown(Exception):
    """The job and its audit entry were not saved. No database text is kept: it can hold the
    address."""


@dataclass(frozen=True)
class Queued:
    job_id: uuid.UUID
    status: str
    new: bool  # False: the job of this course and hour was already queued


class Fetches(Protocol):
    def queue(self, access: CourseAccess, key: str) -> Queued:
        """Queue the fetch and audit the request together, or raise `FetchesDown`."""


def audit_entry(access: CourseAccess, job_id: uuid.UUID, new: bool) -> AuditEntry:
    """Who asked, where, and which job: ids only (OPS-06)."""
    who = access.principal
    return AuditEntry(
        module="grading",
        actor=who.sub,
        action="fetch",
        iss=who.iss,
        lti_context_id=who.context_id,
        object_ids={
            "job": str(job_id),
            "site": access.course.site_id,
            "course": access.course.moodle_course_id,
            "new": int(new),
        },
    )


class PostgresFetches:
    """One short read-write connection per request, with a statement timeout."""

    def __init__(
        self, url: str, timeout_seconds: float, settings: QueueSettings
    ) -> None:
        self._url, self._timeout, self._settings = url, timeout_seconds, settings

    def queue(self, access: CourseAccess, key: str) -> Queued:
        import psycopg  # only a service with a database needs the driver

        run_id = uuid.uuid4()
        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c statement_timeout={ms}",
            ) as conn:
                with conn.transaction():  # the job and its audit entry, or neither
                    job = JobQueue(conn, self._settings).enqueue(
                        JobRequest(
                            run_id=run_id,
                            type="fetch",
                            site_id=access.course.site_id,
                            moodle_course_id=access.course.moodle_course_id,
                            idempotency_key=key,
                            requested_by=access.principal.sub,
                        )
                    )
                    new = job.run_id == run_id  # an existing job keeps its own run id
                    record(conn, audit_entry(access, job.id, new))
        except Exception:  # noqa: BLE001 - the driver's or the audit's text is not passed on
            raise FetchesDown() from None
        return Queued(job.id, job.status, new)


def add_fetch_route(
    app: FastAPI, fetches: Fetches | None, now: Callable[[], datetime]
) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.post(
        "/api/courses/{course}/fetch", status_code=202, dependencies=[Depends(csrf)]
    )
    def fetch(checked: CourseAccess = Depends(access)) -> Any:
        if fetches is None:
            raise refused(503, "database_not_configured")
        key = fetch_key(checked.course.site_id, checked.course.moodle_course_id, now())
        try:
            queued = fetches.queue(checked, key)
        except FetchesDown:
            raise refused(503, "database_unavailable") from None
        return JSONResponse(
            {"job": str(queued.job_id), "status": queued.status, "new": queued.new},
            status_code=202,
            headers={"Cache-Control": "no-store"},
        )

"""POST /api/courses/{course}/fetch: a mentor asks for a fetch of their course (FR-G-01; design §6.1,
§6.4; PRD SEC-02, SEC-09, OPS-06).

The route has course access and the CSRF check (#411), so only a mentor or administrator of the
launched course, from the tool's own page, can call it. It queues a `fetch` job for the course's site
and Moodle course id, both from `shared.course_link`, never from the request. A fetch of the course
that is still queued or running is returned instead of a second one (`queue_course_fetch`, shared
with `grading fetch`); once it has finished, the next request queues a new run (review on #420).
Each request is audited as `fetch` in the same transaction as the queuing: neither is saved without
the other. A failure is logged by its class name only. The fetch worker runs the job.
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from ..jobs.fetch_job import queue_course_fetch
from ..jobs.queue import QueueSettings
from .course_access import CourseAccess, refused


log = logging.getLogger("grading.web")


class FetchesDown(Exception):
    """The job and its audit entry were not saved. No database text is kept: it can hold the
    address."""


@dataclass(frozen=True)
class Queued:
    job_id: uuid.UUID
    status: str
    new: bool  # False: a fetch of this course is already queued or running


class Fetches(Protocol):
    def queue(self, access: CourseAccess) -> Queued:
        """Queue the fetch (or find the one still running) and audit the request together, or
        raise `FetchesDown`."""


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

    def queue(self, access: CourseAccess) -> Queued:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c statement_timeout={ms}",
            ) as conn:
                with conn.transaction():  # the job and its audit entry, or neither
                    job, new = queue_course_fetch(
                        conn,
                        self._settings,
                        access.course.site_id,
                        access.course.moodle_course_id,
                        access.principal.sub,
                    )
                    record(conn, audit_entry(access, job.id, new))
        except Exception as error:  # noqa: BLE001 - the driver's or the audit's text is not passed on
            # The class name explains a 503 (review on #420); the text can hold the address.
            log.warning(
                "fetch not queued",
                extra={"action": "fetch.queue", "error_type": type(error).__name__},
            )
            raise FetchesDown() from None
        return Queued(job.id, job.status, new)


def add_fetch_route(app: FastAPI, fetches: Fetches | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.post(
        "/api/courses/{course}/fetch", status_code=202, dependencies=[Depends(csrf)]
    )
    def fetch(checked: CourseAccess = Depends(access)) -> Any:
        if fetches is None:
            raise refused(503, "database_not_configured")
        try:
            queued = fetches.queue(checked)
        except FetchesDown:
            raise refused(503, "database_unavailable") from None
        return JSONResponse(
            {"job": str(queued.job_id), "status": queued.status, "new": queued.new},
            status_code=202,
            headers={"Cache-Control": "no-store"},
        )

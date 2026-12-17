"""Course-scoped job progress and queued-job cancellation (design §6.1; UI-04, OPS-06)."""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from fastapi import Depends, FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")


@dataclass(frozen=True)
class JobProgress:
    id: uuid.UUID
    type: str
    status: str
    attempts: int
    max_attempts: int
    run_after: datetime
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    worker_last_seen: datetime | None


class JobsDown(Exception):
    """The database did not answer; the error text can contain its address."""


class Jobs(Protocol):
    def get(self, access: CourseAccess, job_id: uuid.UUID) -> JobProgress | None: ...

    def cancel_queued(self, access: CourseAccess, job_id: uuid.UUID) -> str: ...


class PostgresJobs:
    """One short scoped query per request; never returns the job payload or lease owner."""

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url, self._timeout = url, timeout_seconds

    def _connect(self, *, read_only: bool) -> Any:
        import psycopg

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

    def get(self, access: CourseAccess, job_id: uuid.UUID) -> JobProgress | None:
        try:
            with self._connect(read_only=True) as conn:
                row = conn.execute(
                    "SELECT j.id, j.type, j.status, j.attempts, j.max_attempts, "
                    "j.run_after, j.created_at, j.started_at, j.finished_at, j.error_code, "
                    "(SELECT max(h.last_seen) FROM grading.worker_heartbeat h "
                    "WHERE h.worker = split_part(j.lease_owner, '@', 1) "
                    "AND h.host = split_part(split_part(j.lease_owner, '@', 2), '#', 1)) "
                    "FROM grading.job j WHERE j.id = %s AND j.site_id = %s "
                    "AND j.moodle_course_id = %s",
                    (job_id, access.course.site_id, access.course.moodle_course_id),
                ).fetchone()
        except Exception as error:  # noqa: BLE001 - driver text can contain the DB address
            log.warning(
                "job progress unavailable",
                extra={"action": "job.progress", "error_type": type(error).__name__},
            )
            raise JobsDown() from None
        return None if row is None else JobProgress(*row)

    def cancel_queued(self, access: CourseAccess, job_id: uuid.UUID) -> str:
        """Cancel only a queued job. Running handlers cannot be safely interrupted by this route."""
        try:
            with self._connect(read_only=False) as conn:
                with conn.transaction():
                    row = conn.execute(
                        "SELECT status FROM grading.job WHERE id = %s AND site_id = %s "
                        "AND moodle_course_id = %s FOR UPDATE",
                        (
                            job_id,
                            access.course.site_id,
                            access.course.moodle_course_id,
                        ),
                    ).fetchone()
                    if row is None:
                        return "not_found"
                    if row[0] != "queued":
                        return "not_queued"
                    conn.execute(
                        "UPDATE grading.job SET status = 'cancelled', finished_at = now() "
                        "WHERE id = %s AND status = 'queued'",
                        (job_id,),
                    )
                    principal = access.principal
                    record(
                        conn,
                        AuditEntry(
                            module="grading",
                            actor=principal.sub,
                            action="job.cancel",
                            iss=principal.iss,
                            lti_context_id=principal.context_id,
                            object_ids={
                                "job": str(job_id),
                                "site": access.course.site_id,
                                "course": access.course.moodle_course_id,
                            },
                        ),
                    )
        except Exception as error:  # noqa: BLE001 - driver/audit text can contain sensitive data
            log.warning(
                "job cancellation unavailable",
                extra={"action": "job.cancel", "error_type": type(error).__name__},
            )
            raise JobsDown() from None
        return "cancelled"


def add_jobs_routes(app: FastAPI, jobs: Jobs | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.get("/api/courses/{course}/jobs/{job_id}")
    def progress(job_id: uuid.UUID, checked: CourseAccess = Depends(access)) -> Any:
        if jobs is None:
            raise refused(503, "database_not_configured")
        try:
            job = jobs.get(checked, job_id)
        except JobsDown:
            raise refused(503, "database_unavailable") from None
        if job is None:
            raise refused(404, "job_not_found")
        return JSONResponse(
            jsonable_encoder(
                {
                    "job": str(job.id),
                    "type": job.type,
                    "status": job.status,
                    "attempts": job.attempts,
                    "max_attempts": job.max_attempts,
                    "run_after": job.run_after,
                    "created_at": job.created_at,
                    "started_at": job.started_at,
                    "finished_at": job.finished_at,
                    "error_code": job.error_code,
                    "worker_last_seen": job.worker_last_seen,
                }
            ),
            headers={"Cache-Control": "no-store"},
        )

    @app.post(
        "/api/courses/{course}/jobs/{job_id}/cancel",
        status_code=200,
        dependencies=[Depends(csrf)],
    )
    def cancel(job_id: uuid.UUID, checked: CourseAccess = Depends(access)) -> Any:
        if jobs is None:
            raise refused(503, "database_not_configured")
        try:
            result = jobs.cancel_queued(checked, job_id)
        except JobsDown:
            raise refused(503, "database_unavailable") from None
        if result == "not_found":
            raise refused(404, "job_not_found")
        if result == "not_queued":
            raise refused(409, "job_not_cancellable")
        return JSONResponse(
            {"job": str(job_id), "status": "cancelled"},
            headers={"Cache-Control": "no-store"},
        )

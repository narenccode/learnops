"""The grading job queue (design §5.3; §13 row 13), on `grading.job` and `grading.worker_heartbeat`.

* `enqueue` queues a job by its idempotency key; queuing the same key returns the existing job.
* `claim` takes the oldest due job of the types asked for, in one transaction, with
  `FOR UPDATE SKIP LOCKED`, so several workers can ask at once and none waits for another: a
  queued job whose `run_after` has come, or a running one whose lease has expired. Each claim
  counts an attempt. An expired job with no attempts left is marked failed
  (`attempts_exhausted`) instead.
* A `write` job runs once (max_attempts 1): it is never returned to the pool by a lease expiry
  and never queued again after a failure (design §5.3, §10.1; B4 R8, R11). If its worker dies,
  it stays as it is for the mentor to decide; the write attempt record that marks it "unknown"
  comes with the write worker.
* Only the claim that holds the lease can extend it, finish the job or fail it: each of these
  takes the `Job` that `claim` returned and requires the same worker, the same attempt and a lease
  that has not expired (fencing; review on #406). A worker that lost its lease, even to a process
  with the same name, changes nothing; after an expiry the job waits to be claimed again.

The connection must be in autocommit mode: each method opens its own transaction. Times come from
the database clock (`now()`), never from the worker's.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Any, Final, Literal, Protocol
from uuid import UUID

from audit_log import AuditEntry, record

from .. import messages

JobType = Literal["fetch", "check", "http_check", "draft", "similarity", "write"]
JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
EXHAUSTED: Final = "attempts_exhausted"
# name -> (default, lowest, highest); design §6.3 gives the defaults.
_SETTINGS: Final = {
    "GRADING_JOB_LEASE_S": (120, 10, 3600),
    "GRADING_JOB_MAX_ATTEMPTS": (5, 1, 20),
}
_COLUMNS: Final = (
    "id, run_id, type, site_id, moodle_course_id, version_id, payload, status, attempts, "
    "max_attempts, lease_owner, error_code"
)


class Database(Protocol):
    def execute(self, query: str, params: Any = None) -> Any: ...

    def transaction(self) -> AbstractContextManager[Any]: ...


class SettingsError(Exception):
    """A queue setting in the environment is wrong. The message names it, never its value."""


@dataclass(frozen=True)
class QueueSettings:
    lease_s: int = 120
    max_attempts: int = 5


@dataclass(frozen=True)
class JobRequest:
    run_id: UUID
    type: JobType
    site_id: str
    moodle_course_id: int
    idempotency_key: (
        str  # design §5.3: "<type>:..."; the database refuses another prefix
    )
    payload: Mapping[str, Any] = field(default_factory=dict)
    version_id: UUID | None = None
    requested_by: str | None = None  # the mentor's LTI sub, or the command's own name
    run_after_s: int = 0


@dataclass(frozen=True)
class Job:
    id: UUID
    run_id: UUID
    type: JobType
    site_id: str
    moodle_course_id: int
    version_id: UUID | None
    payload: Mapping[str, Any]
    status: JobStatus
    attempts: int
    max_attempts: int
    lease_owner: str | None
    error_code: str | None


def load_queue_settings(environ: Mapping[str, str]) -> QueueSettings:
    values = {name: _whole_number(name, environ) for name in _SETTINGS}
    return QueueSettings(
        lease_s=values["GRADING_JOB_LEASE_S"],
        max_attempts=values["GRADING_JOB_MAX_ATTEMPTS"],
    )


def _whole_number(name: str, environ: Mapping[str, str]) -> int:
    return whole_number(name, environ, _SETTINGS)


def whole_number(
    name: str, environ: Mapping[str, str], table: Mapping[str, tuple[int, int, int]]
) -> int:
    """A whole-number setting from `table` (name: default, lowest, highest)."""
    default, low, high = table[name]
    raw = environ.get(name)
    if raw is None:
        return default
    # ASCII digits only: int() also takes other scripts' digits, underscores and spaces.
    if raw.isascii() and raw.isdigit() and low <= int(raw) <= high:
        return int(raw)
    raise SettingsError(
        messages.QUEUE_SETTING_RANGE.format(
            name=name, low=low, high=high, default=default
        )
    )


class JobQueue:
    def __init__(self, database: Database, settings: QueueSettings) -> None:
        self._db = database
        self._settings = settings

    def enqueue(self, request: JobRequest) -> Job:
        """Queue a job, or return the one already queued with the same key."""
        max_attempts = 1 if request.type == "write" else self._settings.max_attempts
        with self._db.transaction():
            self._db.execute(
                "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, "
                "payload, max_attempts, run_after, idempotency_key, requested_by) "
                "VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, "
                "now() + make_interval(secs => %s), %s, %s) "
                "ON CONFLICT (idempotency_key) DO NOTHING",
                (
                    request.run_id,
                    request.type,
                    request.site_id,
                    request.moodle_course_id,
                    request.version_id,
                    json.dumps(dict(request.payload)),
                    max_attempts,
                    request.run_after_s,
                    request.idempotency_key,
                    request.requested_by,
                ),
            )
            row = self._db.execute(
                f"SELECT {_COLUMNS} FROM grading.job WHERE idempotency_key = %s",
                (request.idempotency_key,),
            ).fetchone()
        return _job(row)

    def claim(self, worker: str, types: Collection[JobType]) -> Job | None:
        """The oldest due job of `types`, now leased to `worker`, or None."""
        while True:
            with self._db.transaction():
                row = self._db.execute(
                    "SELECT id, status, attempts, max_attempts, type, site_id, "
                    "moodle_course_id FROM grading.job "
                    "WHERE type = ANY(%s) AND ("
                    "(status = 'queued' AND run_after <= now()) OR "
                    "(status = 'running' AND lease_expires_at < now() AND type <> 'write')) "
                    "ORDER BY run_after, created_at LIMIT 1 FOR UPDATE SKIP LOCKED",
                    (list(types),),
                ).fetchone()
                if row is None:
                    return None
                job_id, status, attempts, max_attempts, type_, site_id, course_id = row
                if status == "running" and attempts >= max_attempts:
                    self._end(job_id, "failed", EXHAUSTED)
                    worker_kind = worker.split("@", 1)[0] if "@" in worker else type_
                    record(
                        self._db,
                        AuditEntry(
                            module="grading",
                            actor=f"system:grading-{worker_kind}",
                            action="job.failed",
                            object_ids={
                                "job": str(job_id),
                                "site": site_id,
                                "course": course_id,
                                "attempt": attempts,
                                "error": EXHAUSTED,
                            },
                        ),
                    )
                    continue  # look for another job
                claimed = self._db.execute(
                    "UPDATE grading.job SET status = 'running', attempts = attempts + 1, "
                    "lease_owner = %s, "
                    "lease_expires_at = now() + make_interval(secs => %s), "
                    "started_at = coalesce(started_at, now()) "
                    f"WHERE id = %s RETURNING {_COLUMNS}",
                    (worker, self._settings.lease_s, job_id),
                ).fetchone()
            return _job(claimed)

    def extend_lease(self, claim: Job) -> bool:
        """Extend the lease by the configured time; False if this claim no longer holds it."""
        return self._changed(
            "UPDATE grading.job "
            "SET lease_expires_at = now() + make_interval(secs => %s) "
            f"WHERE {_HELD}",
            (self._settings.lease_s, *_fence(claim)),
        )

    def finish(self, claim: Job) -> bool:
        """Mark the job done; False if this claim does not hold it."""
        return self._changed(
            "UPDATE grading.job SET status = 'done', lease_owner = NULL, "
            f"lease_expires_at = NULL, finished_at = now() WHERE {_HELD}",
            _fence(claim),
        )

    def fail(
        self,
        claim: Job,
        error_code: str,
        retry_after_s: int | None = None,
    ) -> bool:
        """Queue the job again after `retry_after_s` while it has attempts left, or mark it
        failed. A write job is never queued again. False if this claim does not hold it."""
        retry = retry_after_s is not None
        return self._changed(
            "UPDATE grading.job SET "
            "status = CASE WHEN %s AND type <> 'write' AND attempts < max_attempts "
            "THEN 'queued' ELSE 'failed' END, "
            "run_after = CASE WHEN %s AND type <> 'write' AND attempts < max_attempts "
            "THEN now() + make_interval(secs => %s) ELSE run_after END, "
            "finished_at = CASE WHEN %s AND type <> 'write' AND attempts < max_attempts "
            "THEN NULL ELSE now() END, "
            "error_code = %s, lease_owner = NULL, lease_expires_at = NULL "
            f"WHERE {_HELD}",
            (retry, retry, retry_after_s or 0, retry, error_code, *_fence(claim)),
        )

    def active(self, type_: JobType, site_id: str, course_id: int) -> Job | None:
        """The oldest job of this type and course that is still queued or running, if any."""
        row = self._db.execute(
            f"SELECT {_COLUMNS} FROM grading.job WHERE type = %s AND site_id = %s AND "
            "moodle_course_id = %s AND status IN ('queued', 'running') "
            "ORDER BY created_at LIMIT 1",
            (type_, site_id, course_id),
        ).fetchone()
        return None if row is None else _job(row)

    def heartbeat(self, worker: str, host: str) -> None:
        """Record that `worker` on `host` is alive (design §5.2; /health, PRD OPS-03)."""
        with self._db.transaction():
            self._db.execute(
                "INSERT INTO grading.worker_heartbeat (worker, host) VALUES (%s, %s) "
                "ON CONFLICT (worker, host) DO UPDATE SET last_seen = now()",
                (worker, host),
            )

    def _end(self, job_id: UUID, status: JobStatus, error_code: str) -> None:
        self._db.execute(
            "UPDATE grading.job SET status = %s, error_code = %s, lease_owner = NULL, "
            "lease_expires_at = NULL, finished_at = now() WHERE id = %s",
            (status, error_code, job_id),
        )

    def _changed(self, query: str, params: tuple[Any, ...]) -> bool:
        with self._db.transaction():
            cursor = self._db.execute(query, params)
            return bool(cursor.rowcount == 1)


# The claim still holds the job: same worker, same attempt, lease not expired (review on #406).
_HELD: Final = (
    "id = %s AND status = 'running' AND lease_owner = %s AND attempts = %s "
    "AND lease_expires_at > now()"
)


def still_held(database: Database, claim: Job, *, lock: bool = False) -> bool:
    """Reads only: does this claim still hold its job in the database? The same fence as every
    update above. The keeper's `lease_lost` event is set only after a renewal fails, so a lease
    can expire in the database before that event is set (review on #468). With `lock`, inside a
    transaction, the job's row stays locked until it ends: `claim` skips locked rows, so no other
    worker can take the job before the caller's writes commit (review on #485)."""
    lock_row = " FOR UPDATE" if lock else ""
    held = database.execute(
        f"SELECT 1 FROM grading.job WHERE {_HELD}{lock_row}", _fence(claim)
    )
    return held.fetchone() is not None


def _fence(claim: Job) -> tuple[UUID, str | None, int]:
    return (claim.id, claim.lease_owner, claim.attempts)


def _job(row: Any) -> Job:
    return Job(*row)

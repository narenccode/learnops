"""The SQL behind the job runner, on `video.job`, `video.step`, `video.lesson` and `video.upload`.

Every change to a job's state is written together with its audit entry (OPS-06), in one transaction.
The connection must be in autocommit mode: each method opens its own transaction.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from audit_log import AuditEntry, record

from video.jobs.pipeline import Lesson

ACTOR = "system:video-worker"


class Database(Protocol):
    def execute(self, query: str, params: Any = None) -> Any: ...

    def transaction(self) -> AbstractContextManager[Any]: ...


@dataclass(frozen=True)
class Job:
    id: str
    lesson_id: str
    attempts: int
    max_attempts: int
    kind: str = "process"

    @property
    def reprocess(self) -> bool:
        return self.kind == "reprocess"


# The completed upload of an optional role, if any (FR-V-02). `{role}` is a fixed word from this file.
_OPTIONAL_KEY = (
    "(SELECT u.storage_key FROM video.upload u WHERE u.lesson_id = l.id "
    "AND u.role = '{role}' AND u.state = 'complete' "
    "ORDER BY u.completed_at DESC NULLS LAST LIMIT 1)"
)


class JobStore:
    def __init__(self, database: Database) -> None:
        self._db = database

    def claim(self, worker: str) -> Job | None:
        """Take the oldest due `process` or `reprocess` job. SKIP LOCKED lets several workers ask at once."""
        with self._db.transaction():
            row = self._db.execute(
                "UPDATE video.job SET state = 'running', locked_by = %s, locked_at = now(), "
                "attempts = attempts + 1 WHERE id = ("
                "SELECT id FROM video.job WHERE kind IN ('process', 'reprocess') AND state = 'queued' "
                "AND run_after <= now() ORDER BY run_after, created_at "
                "FOR UPDATE SKIP LOCKED LIMIT 1) "
                "RETURNING id, lesson_id, attempts, max_attempts, kind",
                (worker,),
            ).fetchone()
            if row is None:
                return None
            job = Job(str(row[0]), str(row[1]), row[2], row[3], row[4])
            if not job.reprocess:  # a re-run leaves the lesson ready and watchable
                self._set_lesson(job.lesson_id, "processing")
            self._audit("job.claim", job, self.lesson(job.lesson_id))
        return job

    def lesson(self, lesson_id: str) -> Lesson:
        row = self._db.execute(
            "SELECT l.id, l.course_slug, l.lesson_id, l.title, l.iss, l.lti_context_id, "
            "(SELECT u.storage_key FROM video.upload u WHERE u.lesson_id = l.id "
            "AND u.role = 'main' AND u.state = 'complete' "
            "ORDER BY u.completed_at DESC NULLS LAST LIMIT 1), l.review_state = 'approved', "
            + _OPTIONAL_KEY.format(role="camera")
            + ", "
            + _OPTIONAL_KEY.format(role="screen")
            + " "
            "FROM video.lesson l WHERE l.id = %s",
            (lesson_id,),
        ).fetchone()
        return Lesson(str(row[0]), *row[1:8], camera_key=row[8], screen_key=row[9])

    def succeeded_steps(self, job_id: str) -> set[str]:
        rows = self._db.execute(
            "SELECT name FROM video.step WHERE job_id = %s AND state IN ('succeeded', 'skipped')",
            (job_id,),
        ).fetchall()
        return {row[0] for row in rows}

    def heartbeat(self, job_id: str, worker: str) -> bool:
        """False when the job is no longer this worker's."""
        row = self._db.execute(
            "UPDATE video.job SET locked_at = now() "
            "WHERE id = %s AND locked_by = %s AND state = 'running' RETURNING id",
            (job_id, worker),
        ).fetchone()
        return row is not None

    def step_started(self, job_id: str, name: str, worker: str) -> None:
        self._db.execute(
            "INSERT INTO video.step (job_id, name, state, attempts, started_at) "
            "SELECT j.id, %s, 'running', 1, now() FROM video.job j "
            "WHERE j.id = %s AND j.locked_by = %s AND j.state = 'running' "
            "ON CONFLICT (job_id, name) DO UPDATE SET "
            "state = 'running', attempts = video.step.attempts + 1, started_at = now(), "
            "finished_at = NULL, error_message = NULL",
            (name, job_id, worker),
        )

    def step_finished(
        self, job_id: str, name: str, worker: str, state: str, error: str | None
    ) -> None:
        self._db.execute(
            "UPDATE video.step s SET state = %s, error_message = %s, finished_at = now() "
            "FROM video.job j WHERE s.job_id = %s AND s.name = %s AND j.id = s.job_id "
            "AND j.locked_by = %s AND j.state = 'running'",
            (state, error, job_id, name, worker),
        )

    def succeed(self, job: Job, lesson: Lesson, worker: str) -> None:
        with self._db.transaction():
            if not self._release(job.id, worker, "succeeded", None, None):
                return
            version = "(SELECT pipeline_version FROM video.job WHERE id = %s)"
            if job.reprocess and lesson.approved:
                change = f"pending_pipeline_version = {version}"
            elif job.reprocess:
                change = f"pipeline_version = {version}"
            else:
                change = (
                    f"state = 'ready', ready_at = now(), pipeline_version = {version}"
                )
            self._db.execute(
                f"UPDATE video.lesson SET {change} WHERE id = %s",  # noqa: S608 - fixed text
                (job.id, job.lesson_id),
            )
            self._audit("job.succeed", job, lesson)

    def fail(
        self,
        job: Job,
        lesson: Lesson,
        worker: str,
        error: str,
        retry_in_s: float | None,
    ) -> None:
        state = "failed" if retry_in_s is None else "queued"
        with self._db.transaction():
            if not self._release(job.id, worker, state, error, retry_in_s):
                return
            if not job.reprocess:
                self._set_lesson(job.lesson_id, state)
            self._audit("job.fail" if retry_in_s is None else "job.retry", job, lesson)

    def recover_stale(self, older_than_s: float) -> int:
        """A worker that stopped leaves its job `running`: queue it again, or fail it for good."""
        with self._db.transaction():
            rows = self._db.execute(
                "UPDATE video.job SET "
                "state = CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END, "
                "finished_at = CASE WHEN attempts < max_attempts THEN NULL ELSE now() END, "
                "locked_by = NULL, locked_at = NULL, "
                "error_message = 'The worker stopped while this job was running.' "
                "WHERE kind IN ('process', 'reprocess') AND state = 'running' "
                "AND locked_at < now() - make_interval(secs => %s) "
                "RETURNING id, lesson_id, attempts, max_attempts, state, kind",
                (older_than_s,),
            ).fetchall()
            for row in rows:
                job = Job(str(row[0]), str(row[1]), row[2], row[3], row[5])
                if not job.reprocess:
                    self._set_lesson(job.lesson_id, row[4])
                self._audit("job.recover", job, self.lesson(job.lesson_id))
        return len(rows)

    def _release(
        self,
        job_id: str,
        worker: str,
        state: str,
        error: str | None,
        retry_in_s: float | None,
    ) -> bool:
        """Only the worker that still holds the job may finish it."""
        row = self._db.execute(
            "UPDATE video.job SET state = %s, error_message = %s, locked_by = NULL, "
            "locked_at = NULL, run_after = now() + make_interval(secs => %s), "
            "finished_at = CASE WHEN %s = 'queued' THEN NULL ELSE now() END "
            "WHERE id = %s AND locked_by = %s AND state = 'running' RETURNING id",
            (state, error, retry_in_s or 0, state, job_id, worker),
        ).fetchone()
        return row is not None

    def _set_lesson(self, lesson_id: str, state: str) -> None:
        self._db.execute(
            "UPDATE video.lesson SET state = %s WHERE id = %s", (state, lesson_id)
        )

    def _audit(self, action: str, job: Job, lesson: Lesson) -> None:
        record(
            self._db,
            AuditEntry(
                module="video",
                actor=ACTOR,
                action=action,
                iss=lesson.iss,
                lti_context_id=lesson.lti_context_id,
                object_ids={"job": job.id, "lesson": lesson.id},
            ),
        )

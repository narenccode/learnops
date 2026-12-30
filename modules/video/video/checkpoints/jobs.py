"""The drafting job: the button queues it, a worker runs it (FR-V-14, design 15.2, OPS-10).

A job of kind `checkpoints` has no retries (`max_attempts` 1): a chapter that fails is reported by its
number and the mentor presses the button again. Which chapter, if only one, is kept in
`pipeline_version` as `checkpoints` or `checkpoints:<n>`, so no table changes. Every state change is
written with its audit entry in one transaction (OPS-06).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from audit_log import AuditEntry, record
from media_paths import MAX_PATH_NUMBER, MIN_PATH_NUMBER
from media_storage.base import MediaStore
from model_interface import ModelError
from model_interface.config import ConfigError as ModelConfigError

from video.chapters import step as chapters_step
from video.checkpoints import drafting, step
from video.checkpoints import job_messages as messages
from video.checkpoints.repository import LessonNotEligible, PostgresRepository
from video.model_calls import CallLogError, model_calls_logged

KIND = "checkpoints"
STEP = "checkpoints"
QUEUE_ACTOR = "system:video-checkpoints"
WORKER_ACTOR = "system:video-worker"


class Database(Protocol):
    def execute(self, query: str, params: Any = None) -> Any: ...

    def transaction(self) -> AbstractContextManager[Any]: ...


@dataclass(frozen=True)
class Job:
    id: str
    lesson_id: str
    chapter: int | None
    course: str
    lesson: str  # the lesson id inside the course: <module>/<lesson>
    iss: str
    lti_context_id: str


def _audit(db: Database, action: str, actor: str, job: str, lesson: str) -> None:
    row = db.execute(
        "SELECT iss, lti_context_id FROM video.lesson WHERE id = %s", (lesson,)
    ).fetchone()
    record(
        db,
        AuditEntry(
            module="video",
            actor=actor,
            action=action,
            iss=row[0],
            lti_context_id=row[1],
            object_ids={"job": job, "lesson": lesson},
        ),
    )


def queue_drafting(
    db: Database, lesson_id: str, chapter: int | None, by_sub: str
) -> str:
    """Queue the drafting of all chapters, or of one. Returns the job's id. A job of the same scope already
    queued or running for the lesson is returned instead of a second one, so pressing the button twice
    is safe; a request of another scope gets a job of its own."""
    if chapter is not None and (
        isinstance(chapter, bool)
        or not isinstance(chapter, int)
        or not MIN_PATH_NUMBER <= chapter <= MAX_PATH_NUMBER
    ):
        raise ValueError("chapter")
    with db.transaction():
        # FOR UPDATE: two presses at once wait for each other and the second finds the first's job.
        found = db.execute(
            "SELECT 1 FROM video.lesson WHERE id = %s AND state = 'ready' "
            "AND review_state = 'approved' AND removed_at IS NULL FOR UPDATE",
            (lesson_id,),
        ).fetchone()
        if found is None:
            raise LessonNotEligible
        version = KIND if chapter is None else f"{KIND}:{chapter}"
        # The same scope (all chapters, or the same one chapter) is the same request, so a second press
        # gets the job already waiting. A different scope is its own job: it is never treated as done
        # by work of another scope. Two jobs may draft one chapter in turn; the later draft wins.
        waiting = db.execute(
            "SELECT id FROM video.job WHERE lesson_id = %s AND kind = %s AND pipeline_version = %s "
            "AND state IN ('queued', 'running') LIMIT 1",
            (lesson_id, KIND, version),
        ).fetchone()
        if waiting is not None:
            return str(waiting[0])
        job = str(
            db.execute(
                "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts, "
                "created_by_sub) VALUES (%s, %s, 'queued', %s, 1, %s) RETURNING id",
                (lesson_id, KIND, version, by_sub),
            ).fetchone()[0]
        )
        _audit(db, "checkpoint.queue", QUEUE_ACTOR, job, lesson_id)
    return job


def _chapter_of(version: str) -> int | None:
    _, _, number = version.partition(":")
    return int(number) if number.isdigit() else None


def claim(db: Database, worker: str) -> Job | None:
    """Take the oldest queued checkpoints job whose lesson has no checkpoints job running. Jobs of the
    video pipeline are never taken here. Two jobs of one lesson never run at once: the lesson's
    advisory lock makes two workers asking together take turns, and the second then sees the first
    running (the check is repeated after the lock, which the first query's snapshot cannot do)."""
    with db.transaction():
        candidate = db.execute(
            "SELECT j.id, j.lesson_id FROM video.job j WHERE j.kind = %s AND j.state = 'queued' "
            "AND j.run_after <= now() AND NOT EXISTS ("
            "SELECT 1 FROM video.job r WHERE r.kind = j.kind AND r.lesson_id = j.lesson_id "
            "AND r.state = 'running') "
            "ORDER BY j.run_after, j.created_at FOR UPDATE SKIP LOCKED LIMIT 1",
            (KIND,),
        ).fetchone()
        if candidate is None:
            return None
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (str(candidate[1]),),
        )
        busy = db.execute(
            "SELECT 1 FROM video.job WHERE kind = %s AND lesson_id = %s AND state = 'running'",
            (KIND, candidate[1]),
        ).fetchone()
        if busy is not None:
            return (
                None  # it will be taken on a later wake-up, when the first job is done
            )
        row = db.execute(
            "UPDATE video.job SET state = 'running', locked_by = %s, locked_at = now(), "
            "attempts = attempts + 1 WHERE id = %s RETURNING id, lesson_id, pipeline_version",
            (worker, candidate[0]),
        ).fetchone()
        lesson = db.execute(
            "SELECT course_slug, lesson_id, iss, lti_context_id FROM video.lesson WHERE id = %s",
            (row[1],),
        ).fetchone()
        db.execute(
            "INSERT INTO video.step (job_id, name, state, attempts, started_at) "
            "VALUES (%s, %s, 'running', 1, now())",
            (row[0], STEP),
        )
        _audit(db, "job.claim", WORKER_ACTOR, str(row[0]), str(row[1]))
    return Job(
        str(row[0]),
        str(row[1]),
        _chapter_of(row[2]),
        lesson[0],
        lesson[1],
        lesson[2],
        lesson[3],
    )


class LostJob(Exception):
    """This worker no longer owns the job (it was recovered), so it must write nothing more."""


def heartbeat(db: Database, job: Job, worker: str) -> bool:
    """Renew the lease: `locked_at` is what `recover_stale` reads. False when the job is not this
    worker's any more."""
    row = db.execute(
        "UPDATE video.job SET locked_at = now() "
        "WHERE id = %s AND locked_by = %s AND state = 'running' RETURNING id",
        (job.id, worker),
    ).fetchone()
    return row is not None


class JobRepository(PostgresRepository):
    """The repository of one running job. A draft is saved only while the job is still this worker's,
    checked in the same transaction as the save and under a lock that `recover_stale` has to wait for,
    so a worker that lost its job cannot write a draft after the recovery."""

    def __init__(self, db: Any, job_id: str, worker: str) -> None:
        super().__init__(db)
        self._job_id = job_id
        self._worker = worker

    def save_draft(self, *args: Any, **kwargs: Any) -> None:
        with self._db.transaction():
            owned = self._db.execute(
                "SELECT 1 FROM video.job WHERE id = %s AND locked_by = %s AND state = 'running' "
                "FOR SHARE",
                (self._job_id, self._worker),
            ).fetchone()
            if owned is None:
                raise LostJob
            super().save_draft(*args, **kwargs)


def _finish(db: Database, job: Job, worker: str, error: str | None) -> None:
    state = "succeeded" if error is None else "failed"
    with db.transaction():
        done = db.execute(
            "UPDATE video.job SET state = %s, error_message = %s, locked_by = NULL, "
            "locked_at = NULL, finished_at = now() "
            "WHERE id = %s AND locked_by = %s AND state = 'running' RETURNING id",
            (state, error, job.id, worker),
        ).fetchone()
        if done is None:
            return  # the job was recovered and belongs to no one now
        db.execute(
            "UPDATE video.step SET state = %s, error_message = %s, finished_at = now() "
            "WHERE job_id = %s AND name = %s",
            (state, error, job.id, STEP),
        )
        _audit(
            db,
            "job.succeed" if error is None else "job.fail",
            WORKER_ACTOR,
            job.id,
            job.lesson_id,
        )


def recover_stale(db: Database, older_than_s: float) -> int:
    """A worker that stopped leaves its job `running`. There are no retries, so the job fails and the
    mentor presses the button again."""
    with db.transaction():
        rows = db.execute(
            "UPDATE video.job SET state = 'failed', locked_by = NULL, locked_at = NULL, "
            "finished_at = now(), error_message = %s WHERE kind = %s AND state = 'running' "
            "AND locked_at < now() - make_interval(secs => %s) RETURNING id, lesson_id",
            (messages.LOST, KIND, older_than_s),
        ).fetchall()
        for job, lesson in rows:
            db.execute(
                "UPDATE video.step SET state = 'failed', error_message = %s, finished_at = now() "
                "WHERE job_id = %s AND name = %s AND state = 'running'",
                (messages.LOST, job, STEP),
            )
            _audit(db, "job.recover", WORKER_ACTOR, str(job), str(lesson))
    return len(rows)


def _renew(db: Database, job: Job, worker: str) -> None:
    """Before each chapter: keep the lease, or stop if the job was recovered."""
    if not heartbeat(db, job, worker):
        raise LostJob


def _run(
    db: Database,
    store: MediaStore,
    job: Job,
    worker: str,
    env: Mapping[str, str],
    connect: Callable[[str], Any],
    log_calls: bool | None,
) -> str | None:
    """The error text to store, or None when every chapter was drafted."""
    repo = JobRepository(db, job.id, worker)
    record_ = repo.lesson(job.course, job.lesson)
    if record_ is None or not (record_.ready and record_.approved):
        return messages.NOT_ELIGIBLE
    folder = f"courses/{job.course}/{job.lesson}"
    try:
        chapters = drafting.read_chapters(store, folder)
        # The call is logged to shared.model_calls (PRD B5.3); without a logger no model is called.
        with model_calls_logged(env, connect, enabled=log_calls):
            outcome = drafting.draft_lesson(
                store,
                repo,
                record_,
                folder,
                job.lesson,
                chapters,
                job.chapter,
                env,
                before_chapter=lambda: _renew(db, job, worker),
            )
    except (
        drafting.DraftError,
        step.StepError,
        chapters_step.StepError,
        CallLogError,
    ) as error:
        return str(error)  # fixed texts that hold no lesson text
    except LessonNotEligible:
        return messages.NOT_ELIGIBLE
    except LostJob:
        return messages.LOST
    except (ModelError, ModelConfigError) as error:
        return messages.STOPPED.format(kind=type(error).__name__)
    if outcome.failed:
        numbers = ", ".join(str(number) for number, _ in sorted(outcome.failed))
        return messages.CHAPTERS_FAILED.format(numbers=numbers)
    return None


def run_one(
    db: Database,
    store: MediaStore,
    worker: str,
    env: Mapping[str, str],
    connect: Callable[[str], Any],
    *,
    log_calls: bool | None = None,
) -> bool:
    """Run the next due job. False when nothing was due."""
    job = claim(db, worker)
    if job is None:
        return False
    try:
        error = _run(db, store, job, worker, env, connect, log_calls)
    except Exception as unexpected:  # noqa: BLE001 - its text can hold paths, addresses or lesson text
        error = messages.STOPPED.format(kind=type(unexpected).__name__)
    _finish(db, job, worker, error)
    return True


def run_due(
    db: Database,
    store: MediaStore,
    worker: str,
    env: Mapping[str, str],
    connect: Callable[[str], Any],
    stop: threading.Event,
    *,
    stale_after_s: float = 0,
    log_calls: bool | None = None,
) -> int:
    """One wake-up: do nothing unless `FEATURE_CHECKPOINTS=true`, else run every due job."""
    if not drafting.enabled(env):
        return 0
    if stale_after_s:
        recover_stale(db, stale_after_s)
    ran = 0
    while not stop.is_set() and run_one(
        db, store, worker, env, connect, log_calls=log_calls
    ):
        ran += 1
    return ran

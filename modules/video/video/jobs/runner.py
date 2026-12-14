"""Run one job: its steps in order, each recorded, with a retry when a required step fails."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Protocol

from video.jobs.pipeline import OPTIONAL, PIPELINE, Lesson, StepFailed
from video.jobs.store import Job

RETRY_BACKOFF_S = 60  # times the number of attempts made


class Store(Protocol):
    def claim(self, worker: str) -> Job | None: ...
    def lesson(self, lesson_id: str) -> Lesson: ...
    def succeeded_steps(self, job_id: str) -> set[str]: ...
    def heartbeat(self, job_id: str, worker: str) -> bool: ...
    def step_started(self, job_id: str, name: str, worker: str) -> None: ...
    def step_finished(
        self, job_id: str, name: str, worker: str, state: str, error: str | None
    ) -> None: ...
    def succeed(self, job: Job, lesson: Lesson, worker: str) -> None: ...
    def fail(
        self,
        job: Job,
        lesson: Lesson,
        worker: str,
        error: str,
        retry_in_s: float | None,
    ) -> None: ...


Execute = Callable[[str, Lesson], "str | None"]
Prepare = Callable[[Lesson], None]
Publish = Callable[[Lesson, str], None]


def _retry_in(job: Job) -> int | None:
    return RETRY_BACKOFF_S * job.attempts if job.attempts < job.max_attempts else None


def run_one(
    store: Store,
    execute: Execute,
    worker: str,
    prepare: Prepare | None = None,
    publish: Publish | None = None,
) -> bool:
    """Returns False when nothing was due. A step that succeeded earlier is not run again."""
    job = store.claim(worker)
    if job is None:
        return False
    lesson = replace(store.lesson(job.lesson_id), reprocess=job.reprocess)
    done = store.succeeded_steps(job.id)
    if prepare and not done:
        prepare(lesson)
    for name in PIPELINE:
        if name in done:
            continue
        if not store.heartbeat(job.id, worker):
            return True  # the job was recovered and belongs to another worker now
        store.step_started(job.id, name, worker)
        try:
            state = execute(name, lesson) or "succeeded"
        except StepFailed as error:
            reason = str(error)
        except Exception as error:
            # The text of an unforeseen error can hold paths, so only its type is kept.
            reason = f"The {name} step stopped on an unexpected {type(error).__name__}."
        else:
            store.step_finished(job.id, name, worker, state, None)
            continue
        store.step_finished(job.id, name, worker, "failed", reason)
        if name in OPTIONAL:
            continue
        store.fail(job, lesson, worker, reason, _retry_in(job))
        return True
    if publish:
        if not store.heartbeat(job.id, worker):
            return True
        # Read again: a lesson approved while the steps ran must not be written over.
        lesson = replace(store.lesson(job.lesson_id), reprocess=job.reprocess)
        try:
            publish(lesson, job.id)
        except OSError:  # its text can hold paths
            reason = "The new files could not be put in place. The old ones are kept."
            store.fail(job, lesson, worker, reason, _retry_in(job))
            return True
    store.succeed(job, lesson, worker)
    return True

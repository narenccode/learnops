"""The loop every grading worker runs (design §5.3, §6.4; §13 row 13; PRD OPS-03, OPS-06).

* It claims one due job of its types at a time and calls that type's handler. A handler that
  returns has done the job. One that raises `Retry` asks for the job to be queued again after a
  backoff (30 s, doubling, at most 15 min) while attempts are left; a `write` job is never queued
  again (the queue refuses it). `Failed`, or any other error, fails the job. An unexpected error is
  logged by its class name only and stored as `unexpected_error`.
* While a handler runs, a keeper thread on its own connection extends the lease every third of the
  lease time and writes the heartbeat. If the lease is lost (it expired, and another worker may
  hold the job now), the keeper sets `JobContext.lease_lost`; the runner then neither finishes nor
  fails the job, and records `job.lease_lost`.
* `max_run_s` is the longest a handler may hold a job (review on #412: otherwise a handler that
  never returns keeps its lease for ever). Past it the keeper stops extending the lease and sets
  `lease_lost`; the lease runs out, the job returns to the queue for its next attempt, and
  `job.timed_out` is recorded. A Python thread cannot be killed, so the handler must check
  `lease_lost` and its own calls must time out (the Moodle client's do).
* The heartbeat (`grading.worker_heartbeat`, keyed by the worker's kind and host) is written at
  start, between jobs and during long jobs, every 30 s: well inside /health's 120 s window.
* `stop` (set on SIGTERM or SIGINT by `stop_on_signals`) ends the loop: no new claim, and the job
  in hand is finished first. A worker killed outright is covered by the lease expiring.
* If the database does not answer, the runner logs it, waits (doubling, at most 60 s), connects
  again and goes on; meanwhile its heartbeat stops, which /health shows.
* Every job that ends failed, and every lost lease, is written to `shared.audit_log` as
  `system:grading-<kind>`, with the job, site and course ids only: never the payload.

Times for the lease and heartbeat come from the database (`now()`); this module only waits.
"""

from __future__ import annotations

import logging
import signal
import socket
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from audit_log import AuditEntry, record
from audit_log.entry import OBJECT_TEXT

from .queue import Database, Job, JobQueue, JobType, QueueSettings

log = logging.getLogger("grading.worker")

HEARTBEAT_S: Final = 30.0
IDLE_S: Final = 5.0  # wait after a claim found nothing
RETRY_BASE_S: Final = 30
RETRY_MAX_S: Final = 900
OUTAGE_MAX_S: Final = 60.0
UNEXPECTED: Final = "unexpected_error"


class Retry(Exception):
    """Queue the job again later, while it has attempts left. `code` is stored as its error."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Failed(Exception):
    """Fail the job now. `code` is stored as its error."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class JobContext:
    job: Job
    lease_lost: (
        threading.Event
    )  # a long handler checks it and stops early when it is set


Handler = Callable[[JobContext], None]
Connect = Callable[[], Database]


def backoff_s(attempts: int) -> int:
    """Seconds before a retry, after `attempts` attempts: 30, 60, 120, ... at most 900."""
    return int(min(RETRY_MAX_S, RETRY_BASE_S * 2 ** max(0, attempts - 1)))


def stop_on_signals(stop: threading.Event) -> None:
    """Set `stop` on SIGTERM (a container being stopped) and SIGINT (Ctrl+C)."""

    def handle(_signum: int, _frame: Any) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)


def _close(connection: Database | None) -> None:
    close = getattr(connection, "close", None)
    if close is not None:
        try:
            close()
        except Exception:  # noqa: BLE001 - a connection that is already broken
            pass


class Runner:
    def __init__(
        self,
        kind: str,
        handlers: Mapping[JobType, Handler],
        connect: Connect,
        settings: QueueSettings,
        *,
        host: str | None = None,
        stop: threading.Event | None = None,
        heartbeat_s: float = HEARTBEAT_S,
        idle_s: float = IDLE_S,
        outage_max_s: float = OUTAGE_MAX_S,
        queue_class: Callable[[Database, QueueSettings], JobQueue] = JobQueue,
        before_claim: Callable[[Database], object] | None = None,
        max_run_s: float | None = None,
    ) -> None:
        if not handlers:
            raise ValueError("a runner needs at least one handler")
        self.kind = kind
        self.host = host or socket.gethostname()
        # One owner per process run, so a restarted worker of the same name is another owner.
        self.owner = f"{kind}@{self.host}#{uuid.uuid4().hex[:8]}"
        self.actor = f"system:grading-{kind}"
        self.stop = stop or threading.Event()
        self._handlers = dict(handlers)
        self._connect = connect
        self._queue_class = queue_class  # tests pass a fake
        self._settings = settings
        self._heartbeat_s = heartbeat_s
        self._idle_s = idle_s
        self._outage_max_s = outage_max_s
        self._max_run_s = max_run_s
        self._before_claim = before_claim
        self._connection: Database | None = None
        self._queue: JobQueue | None = None
        self._next_beat = 0.0  # a monotonic time; 0 means "now"

    def run(self) -> None:
        """Run until `stop` is set."""
        outage_s = 1.0
        while not self.stop.is_set():
            try:
                queue = self._open()
                self._beat_if_due(queue)
                if before_claim := self._before_claim:
                    before_claim(self._connection)
                job = queue.claim(self.owner, list(self._handlers))
            except Exception as error:  # noqa: BLE001 - the database did not answer
                self._lost_database(error)
                self.stop.wait(outage_s)
                outage_s = min(self._outage_max_s, outage_s * 2)
                continue
            outage_s = 1.0
            if job is None:
                self.stop.wait(self._idle_s)
                continue
            self._run(queue, job)
        _close(self._connection)
        self._connection = self._queue = None
        log.info("worker stopped", extra={"action": f"worker.{self.kind}.stop"})

    def _open(self) -> JobQueue:
        if self._queue is None:
            self._connection = self._connect()
            self._queue = self._queue_class(self._connection, self._settings)
            self._next_beat = 0.0
        return self._queue

    def _lost_database(self, error: Exception) -> None:
        log.warning(
            "database unavailable",
            extra={
                "action": f"worker.{self.kind}.database",
                "error_type": type(error).__name__,
            },
        )
        _close(self._connection)
        self._connection = self._queue = None

    def _beat_if_due(self, queue: JobQueue) -> None:
        now = time.monotonic()
        if now >= self._next_beat:
            queue.heartbeat(self.kind, self.host)
            self._next_beat = now + self._heartbeat_s

    def _run(self, queue: JobQueue, job: Job) -> None:
        lost, done, timed_out = threading.Event(), threading.Event(), threading.Event()
        keeper = threading.Thread(
            target=self._keep,
            args=(job, lost, done, timed_out),
            name=f"lease-{job.id}",
            daemon=True,
        )
        keeper.start()
        outcome, code = "done", ""
        try:
            self._handlers[job.type](JobContext(job, lost))
        except Retry as wanted:
            outcome, code = "retry", wanted.code
        except Failed as wanted:
            outcome, code = "failed", wanted.code
        except Exception as error:  # noqa: BLE001 - the handler's text can hold learner data
            outcome, code = "failed", UNEXPECTED
            log.error(
                "job failed",
                extra={"action": f"job.{job.type}", "error_type": type(error).__name__},
            )
        finally:
            done.set()
            keeper.join()
        if lost.is_set():
            self._audit(
                "job.timed_out" if timed_out.is_set() else "job.lease_lost", job
            )
            return
        try:
            if outcome == "done":
                held = queue.finish(job)
            elif outcome == "retry":
                held = queue.fail(job, code, backoff_s(job.attempts))
            else:
                held = queue.fail(job, code)
        except Exception as error:  # noqa: BLE001 - the lease runs out and the job comes back
            self._lost_database(error)
            return
        if not held:
            self._audit("job.lease_lost", job)
        elif outcome == "failed" or (
            outcome == "retry"
            and (job.type == "write" or job.attempts >= job.max_attempts)
        ):
            self._audit("job.failed", job, code)
        log.info("job ended", extra={"action": f"job.{job.type}", "status": outcome})

    def _keep(
        self,
        job: Job,
        lost: threading.Event,
        done: threading.Event,
        timed_out: threading.Event,
    ) -> None:
        """Extend the lease and write the heartbeat until the handler is done (own connection),
        or until the handler has run `max_run_s`."""
        tick = min(self._settings.lease_s / 3, self._heartbeat_s)
        if self._max_run_s is not None:
            tick = min(tick, self._max_run_s)
        deadline = (
            None if self._max_run_s is None else time.monotonic() + self._max_run_s
        )
        connection: Database | None = None
        queue: JobQueue | None = None
        while not done.wait(tick):
            if deadline is not None and time.monotonic() >= deadline:
                timed_out.set()
                lost.set()  # no more extensions: the lease runs out and the job comes back
                log.warning("job timed out", extra={"action": f"job.{job.type}"})
                break
            try:
                if queue is None:
                    connection = self._connect()
                    queue = self._queue_class(connection, self._settings)
                if not queue.extend_lease(job):
                    lost.set()
                    break
                queue.heartbeat(self.kind, self.host)
            except Exception as error:  # noqa: BLE001 - try again on the next tick
                log.warning(
                    "lease not extended",
                    extra={
                        "action": f"job.{job.type}",
                        "error_type": type(error).__name__,
                    },
                )
                _close(connection)
                connection = queue = None
        _close(connection)

    def _audit(self, action: str, job: Job, code: str = "") -> None:
        ids: dict[str, str | int] = {
            "job": str(job.id),
            "site": job.site_id,
            "course": job.moodle_course_id,
            "attempt": job.attempts,
        }
        if code and OBJECT_TEXT.fullmatch(code):
            ids["error"] = code
        entry = AuditEntry(
            module="grading", actor=self.actor, action=action, object_ids=ids
        )
        database = self._connection
        if database is None:
            return
        try:
            with database.transaction():
                record(database, entry)
        except Exception as error:  # noqa: BLE001 - the job's own state is already saved
            log.warning(
                "audit entry not written",
                extra={"action": action, "error_type": type(error).__name__},
            )

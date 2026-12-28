"""The worker loop (design §5.3, §6.4; §13 row 13; PRD OPS-03, OPS-06; tests T13, T14).

No database: a fake queue with the real queue's methods, and a fake connection that keeps the
audit inserts. Waits are made short. Test data only.
"""

from __future__ import annotations

import io
import json
import logging
import signal
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from typing import Any

import pytest

from grading.jobs.queue import Job, QueueSettings
from grading.jobs.runner import (
    UNEXPECTED,
    Failed,
    JobContext,
    Retry,
    Runner,
    backoff_s,
    stop_on_signals,
)
from grading.web.logs import configure_logging

PAYLOAD = {"repository": "https://git.example.invalid/learner-7/secret-project"}


def job(
    type_: str = "fetch", attempts: int = 1, max_attempts: int = 5, owner: str = "x"
) -> Job:
    return Job(
        uuid.uuid4(),
        uuid.uuid4(),
        type_,  # type: ignore[arg-type]
        "moodle53",
        6,
        None,
        PAYLOAD,
        "running",
        attempts,
        max_attempts,
        owner,
        None,
    )


class State:
    """What the fake database and queue saw. When no job is left, the runner is stopped."""

    def __init__(self, jobs: list[Job], stop: threading.Event) -> None:
        self.jobs = list(jobs)
        self.stop = stop
        self.claims: list[tuple[str, tuple[str, ...]]] = []
        self.ended: list[tuple[str, str | None, int | None]] = []
        self.extends = 0
        self.extend_ok: Callable[[], bool] = lambda: True
        self.end_ok = True
        self.heartbeats: list[tuple[str, str]] = []
        self.audits: list[tuple[Any, ...]] = []
        self.connects = 0
        self.closed = 0
        self.broken_connects = 0  # this many connects fail first
        self.broken_claims = 0  # this many claims fail first


class FakeDatabase:
    def __init__(self, state: State) -> None:
        self.state = state

    def execute(self, query: str, params: Any = None) -> Any:
        assert "audit_log" in query
        self.state.audits.append(params)

    def transaction(self) -> Any:
        return nullcontext()

    def close(self) -> None:
        self.state.closed += 1


class FakeQueue:
    def __init__(self, database: FakeDatabase, settings: QueueSettings) -> None:
        self.s = database.state

    def claim(self, worker: str, types: Any) -> Job | None:
        self.s.claims.append((worker, tuple(types)))
        if self.s.broken_claims:
            self.s.broken_claims -= 1
            raise OSError("server closed the connection: host=db password=pw")
        if not self.s.jobs:
            self.s.stop.set()
            return None
        return self.s.jobs.pop(0)

    def extend_lease(self, claim: Job) -> bool:
        self.s.extends += 1
        return self.s.extend_ok()

    def finish(self, claim: Job) -> bool:
        self.s.ended.append(("done", None, None))
        return self.s.end_ok

    def fail(
        self, claim: Job, error_code: str, retry_after_s: int | None = None
    ) -> bool:
        self.s.ended.append(("fail", error_code, retry_after_s))
        return self.s.end_ok

    def heartbeat(self, worker: str, host: str) -> None:
        self.s.heartbeats.append((worker, host))


def runner(
    jobs: list[Job],
    handler: Callable[[JobContext], None] = lambda context: None,
    *,
    lease_s: int = 120,
    heartbeat_s: float = 30.0,
) -> tuple[Runner, State]:
    stop = threading.Event()
    state = State(jobs, stop)

    def connect() -> FakeDatabase:
        state.connects += 1
        if state.broken_connects:
            state.broken_connects -= 1
            raise OSError("could not connect: password=pw")
        return FakeDatabase(state)

    work = Runner(
        "fetch",
        {"fetch": handler, "http_check": handler},
        connect,  # type: ignore[arg-type]
        QueueSettings(lease_s=lease_s),
        host="tools-1",
        stop=stop,
        heartbeat_s=heartbeat_s,
        idle_s=0.01,
        outage_max_s=0.02,
        queue_class=FakeQueue,  # type: ignore[arg-type]
    )
    return work, state


def audit_rows(state: State) -> list[tuple[str, str, dict[str, Any]]]:
    """(actor, action, object ids) of each audit insert."""
    return [(p[1], p[2], json.loads(p[5])) for p in state.audits]


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    configure_logging("INFO", stream)
    yield stream
    for name in ("grading", "uvicorn"):
        logging.getLogger(name).handlers.clear()


# --- outcomes -----------------------------------------------------------------------------------


def test_a_job_that_returns_is_finished() -> None:
    seen: list[Job] = []
    work, state = runner([job()], lambda context: seen.append(context.job))
    work.run()
    assert len(seen) == 1 and state.ended == [("done", None, None)]
    assert state.audits == []
    # It asked only for the types it has handlers for, under its own owner name.
    assert state.claims[0] == (work.owner, ("fetch", "http_check"))


def test_a_retry_is_queued_again_after_a_doubling_backoff() -> None:
    def retry(context: JobContext) -> None:
        raise Retry("moodle_unavailable")

    work, state = runner([job(attempts=3)], retry)
    work.run()
    assert state.ended == [("fail", "moodle_unavailable", 120)]
    assert state.audits == []  # attempts are left: not a failure yet


def test_backoff_doubles_and_stops_at_fifteen_minutes() -> None:
    assert [backoff_s(n) for n in (1, 2, 3, 4, 5, 6, 10)] == [
        30,
        60,
        120,
        240,
        480,
        900,
        900,
    ]


@pytest.mark.parametrize(
    ("the_job", "audited"),
    [(job(attempts=5, max_attempts=5), True), (job("http_check", 1, 5), False)],
    ids=["last attempt", "attempts left"],
)
def test_a_retry_on_the_last_attempt_is_audited_as_failed(
    the_job: Job, audited: bool
) -> None:
    def retry(context: JobContext) -> None:
        raise Retry("moodle_unavailable")

    work, state = runner([the_job], retry)
    work.run()
    assert bool(state.audits) is audited


def test_a_write_job_that_asks_for_a_retry_is_audited_as_failed() -> None:
    # The queue never queues a write again (design §5.3); the runner records it as failed.
    def retry(context: JobContext) -> None:
        raise Retry("moodle_unavailable")

    work, state = runner([job("write", 1, 1)], retry)
    work._handlers["write"] = retry  # type: ignore[index]
    work.run()
    assert [row[1] for row in audit_rows(state)] == ["job.failed"]


def test_a_failed_job_is_failed_and_audited_without_its_payload() -> None:
    def fail(context: JobContext) -> None:
        raise Failed("course_not_found")

    the_job = job()
    work, state = runner([the_job], fail)
    work.run()
    assert state.ended == [("fail", "course_not_found", None)]
    assert audit_rows(state) == [
        (
            "system:grading-fetch",
            "job.failed",
            {
                "job": str(the_job.id),
                "site": "moodle53",
                "course": 6,
                "attempt": 1,
                "error": "course_not_found",
            },
        )
    ]
    assert "learner-7" not in repr(state.audits)


def test_an_unexpected_error_fails_the_job_and_logs_its_class_only(
    logs: io.StringIO,
) -> None:
    def crash(context: JobContext) -> None:
        raise RuntimeError(f"could not read {PAYLOAD['repository']}")

    work, state = runner([job()], crash)
    work.run()
    assert state.ended == [("fail", UNEXPECTED, None)]
    text = logs.getvalue()
    assert (
        "RuntimeError" in text
        and "learner-7" not in text
        and "could not read" not in text
    )


# --- the lease and the heartbeat (design §5.3, OPS-03) -------------------------------------------


def test_a_long_job_keeps_its_lease_and_heartbeat() -> None:
    def slow(context: JobContext) -> None:
        time.sleep(0.35)

    # lease_s=0.3 is shorter than the database allows; it only makes the keeper tick fast.
    work, state = runner([job()], slow, lease_s=0.3, heartbeat_s=0.05)  # type: ignore[arg-type]
    work.run()
    assert state.extends >= 2
    assert (
        state.heartbeats.count(("fetch", "tools-1")) >= 3
    )  # start, during, between jobs
    assert state.ended == [("done", None, None)]


def test_a_lost_lease_stops_the_job_from_being_finished() -> None:
    seen: list[bool] = []

    def slow(context: JobContext) -> None:
        context.lease_lost.wait(2)
        seen.append(context.lease_lost.is_set())

    work, state = runner([job()], slow, lease_s=0.15)  # type: ignore[arg-type]
    state.extend_ok = lambda: False
    work.run()
    assert seen == [True]  # the handler could see it and stop early
    assert (
        state.ended == []
    )  # neither finished nor failed: another worker may hold it now
    assert [row[1] for row in audit_rows(state)] == ["job.lease_lost"]


def test_a_finish_refused_by_the_fence_is_a_lost_lease() -> None:
    work, state = runner([job()])
    state.end_ok = False
    work.run()
    assert [row[1] for row in audit_rows(state)] == ["job.lease_lost"]


def test_the_heartbeat_is_written_at_start_and_not_on_every_empty_claim() -> None:
    work, state = runner([job(), job(), job()], heartbeat_s=60)
    work.run()
    assert state.heartbeats == [("fetch", "tools-1")]


def test_each_run_of_a_worker_has_its_own_owner_name() -> None:
    first, _ = runner([])
    second, _ = runner([])
    assert first.owner != second.owner
    assert first.owner.startswith("fetch@tools-1#")


# --- stopping (design §6.4) ---------------------------------------------------------------------


def test_a_stop_during_a_job_finishes_it_and_claims_nothing_more() -> None:
    work, state = runner([job(), job()])

    def stopped_midway(context: JobContext) -> None:
        work.stop.set()  # what SIGTERM does

    work._handlers["fetch"] = stopped_midway  # type: ignore[index]
    thread = threading.Thread(target=work.run, daemon=True)
    thread.start()
    thread.join(5)
    assert not thread.is_alive(), "the runner did not stop"
    assert state.ended == [("done", None, None)]
    assert len(state.claims) == 1 and len(state.jobs) == 1
    assert state.closed == 1  # the connection is closed on the way out


def test_sigterm_and_sigint_set_the_stop() -> None:
    previous = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        for which in (signal.SIGTERM, signal.SIGINT):
            stop = threading.Event()
            stop_on_signals(stop)
            signal.raise_signal(which)
            assert stop.is_set()
    finally:
        for which, handler in previous.items():
            signal.signal(which, handler)


# --- the database going away --------------------------------------------------------------------


def test_a_database_that_does_not_answer_is_waited_for_and_reconnected(
    logs: io.StringIO,
) -> None:
    work, state = runner([job()])
    state.broken_connects = 2
    state.broken_claims = 1
    work.run()
    assert state.ended == [("done", None, None)]
    assert state.connects == 4  # two refused, one whose claim broke, one that worked
    text = logs.getvalue()
    assert "OSError" in text and "password" not in text and "host=db" not in text


def test_a_finish_that_cannot_reach_the_database_leaves_the_job_to_its_lease() -> None:
    work, state = runner([job()])

    def broken_finish(claim: Job) -> bool:
        raise OSError("connection lost")

    original = FakeQueue.finish
    FakeQueue.finish = lambda self, claim: broken_finish(claim)  # type: ignore[method-assign]
    try:
        work.run()
    finally:
        FakeQueue.finish = original  # type: ignore[method-assign]
    assert (
        state.audits == []
    )  # nothing claimed it failed; the lease runs out and it comes back


def test_a_runner_needs_a_handler() -> None:
    with pytest.raises(ValueError):
        Runner("fetch", {}, lambda: None, QueueSettings())  # type: ignore[arg-type,return-value]


def test_a_handler_past_its_time_limit_loses_the_job_and_is_audited() -> None:
    # Review on #412: without a limit, a handler that never returns keeps its lease for ever.
    seen: list[bool] = []

    def hangs(context: JobContext) -> None:
        context.lease_lost.wait(5)
        seen.append(context.lease_lost.is_set())

    work, state = runner([job()], hangs)
    work._max_run_s = 0.1
    started = time.monotonic()
    work.run()
    assert seen == [True] and time.monotonic() - started < 3
    assert (
        state.ended == []
    )  # the lease runs out and the job comes back for its next attempt
    assert [row[1] for row in audit_rows(state)] == ["job.timed_out"]

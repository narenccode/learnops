"""The worker loop on PostgreSQL 16 (design §5.3, §6.4; §13 row 13; PRD OPS-03, OPS-06; tests T13,
T14).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. A lease of 2 s (shorter than the setting allows) keeps the waits short. Test data only.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from grading.jobs.queue import JobQueue, JobRequest, QueueSettings
from grading.jobs.runner import Failed, JobContext, Runner
from grading.web.health import RECENT_S, PostgresHeartbeats

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
SETTINGS = QueueSettings(lease_s=2, max_attempts=3)

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def _migrations() -> list[Any]:
    from db_migrate.discovery import discover

    found = discover(ROOT)
    return [m for m in found if m.area == "shared"] + [
        m for m in found if m.area == "grading"
    ]


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute(
            "CREATE SCHEMA shared"
        )  # the migration runner makes it, not a migration
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        conn.execute("DELETE FROM grading.job")
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    for table in ("grading.job", "grading.worker_heartbeat", "shared.audit_log"):
        database.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    return database


def connect() -> Any:
    assert psycopg is not None
    return psycopg.connect(URL, autocommit=True)


def enqueue(db: Any, count: int) -> list[uuid.UUID]:
    queue = JobQueue(db, SETTINGS)
    return [
        queue.enqueue(
            JobRequest(
                uuid.UUID(int=1),
                "fetch",
                "moodle53",
                6,
                f"fetch:moodle53:6:{n}:r1",
                {"assignment": n},
            )
        ).id
        for n in range(count)
    ]


def make(handler: Callable[[JobContext], None], host: str = "tools-1") -> Runner:
    return Runner(
        "fetch",
        {"fetch": handler},
        connect,
        SETTINGS,
        host=host,
        heartbeat_s=0.5,
        idle_s=0.05,
    )


def run_until(
    runners: list[Runner], done: Callable[[], bool], timeout_s: float = 20
) -> None:
    threads = [threading.Thread(target=r.run, daemon=True) for r in runners]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + timeout_s
    while not done() and time.monotonic() < deadline:
        time.sleep(0.05)
    for r in runners:
        r.stop.set()
    for thread in threads:
        thread.join(10)
    assert done(), "the runners did not finish in time"


def statuses(db: Any) -> list[tuple[str, int]]:
    return db.execute(
        "SELECT status, attempts FROM grading.job ORDER BY created_at"
    ).fetchall()


def test_two_workers_never_run_the_same_job(db: Any) -> None:
    ids = enqueue(db, 20)
    seen: list[uuid.UUID] = []
    lock = threading.Lock()

    def handler(context: JobContext) -> None:
        time.sleep(0.01)
        with lock:
            seen.append(context.job.id)

    run_until(
        [make(handler, "tools-1"), make(handler, "tools-2")], lambda: len(seen) >= 20
    )
    time.sleep(0.2)  # let the last finish land
    assert sorted(seen) == sorted(ids)  # each once
    assert statuses(db) == [("done", 1)] * 20


def test_a_long_job_keeps_its_lease_past_the_lease_time(db: Any) -> None:
    enqueue(db, 1)
    stolen: list[Any] = []

    def slow(context: JobContext) -> None:
        time.sleep(3.0)  # longer than the 2 s lease
        stolen.append(JobQueue(db, SETTINGS).claim("thief", ["fetch"]))
        time.sleep(0.5)

    run_until([make(slow)], lambda: statuses(db) == [("done", 1)])
    assert stolen == [None]  # the lease was still held, so nobody else could take it


def test_a_job_of_a_killed_worker_is_taken_again_after_its_lease(db: Any) -> None:
    # T14: a worker claims and dies (no keeper, no finish); the lease runs out.
    enqueue(db, 1)
    assert JobQueue(db, SETTINGS).claim("fetch@dead#00000000", ["fetch"]) is not None
    db.execute("UPDATE grading.job SET lease_expires_at = now() - interval '1 second'")
    seen: list[int] = []
    run_until(
        [make(lambda c: seen.append(c.job.attempts))],
        lambda: statuses(db) == [("done", 2)],
    )
    assert seen == [2]


def test_a_worker_that_lost_its_lease_does_not_finish_the_job(db: Any) -> None:
    enqueue(db, 1)
    taken = threading.Event()

    def slow(context: JobContext) -> None:
        # Meanwhile the lease is made to run out and another worker takes the job.
        db.execute(
            "UPDATE grading.job SET lease_expires_at = now() - interval '1 second'"
        )
        thief = JobQueue(db, SETTINGS).claim("thief", ["fetch"])
        assert thief is not None
        taken.set()
        context.lease_lost.wait(5)
        assert JobQueue(db, SETTINGS).finish(thief)

    run_until([make(slow)], lambda: taken.is_set() and statuses(db) == [("done", 2)])
    time.sleep(0.3)
    actions = db.execute("SELECT actor, action FROM shared.audit_log").fetchall()
    assert actions == [("system:grading-fetch", "job.lease_lost")]


def test_the_heartbeat_is_what_health_counts(db: Any) -> None:
    enqueue(db, 1)
    run_until([make(lambda c: None)], lambda: statuses(db) == [("done", 1)])
    rows = db.execute("SELECT worker, host FROM grading.worker_heartbeat").fetchall()
    assert rows == [("fetch", "tools-1")]
    assert PostgresHeartbeats(URL, 5.0).recent_workers(RECENT_S) == 1


def test_a_failed_job_is_audited_with_ids_only(db: Any) -> None:
    (job_id,) = enqueue(db, 1)

    def fail(context: JobContext) -> None:
        raise Failed("course_not_found")

    run_until([make(fail)], lambda: statuses(db) == [("failed", 1)])
    time.sleep(0.2)
    rows = db.execute(
        "SELECT module, actor, action, iss, lti_context_id, object_ids FROM shared.audit_log"
    ).fetchall()
    assert len(rows) == 1
    module, actor, action, iss, context_id, ids = rows[0]
    assert (module, actor, action, iss, context_id) == (
        "grading",
        "system:grading-fetch",
        "job.failed",
        None,
        None,
    )
    assert ids == {
        "job": str(job_id),
        "site": "moodle53",
        "course": 6,
        "attempt": 1,
        "error": "course_not_found",
    }
    assert "assignment" not in json.dumps(ids)  # the payload is never copied
    error = db.execute("SELECT error_code FROM grading.job").fetchone()[0]
    assert error == "course_not_found"

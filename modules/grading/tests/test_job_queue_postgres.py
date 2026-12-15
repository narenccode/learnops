"""The grading job queue on PostgreSQL 16 (design §5.3; §13 row 13).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
grading migrations are applied with the shared runner's discovery and reverted at the end. Every
test empties grading.job first. Time is moved by editing run_after and lease_expires_at, never by
waiting.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import replace
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from grading.jobs.queue import Job, JobQueue, JobRequest, QueueSettings

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
SETTINGS = QueueSettings(lease_s=120, max_attempts=3)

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
        conn.execute("CREATE SCHEMA shared")
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        # The version a write job names (a job's version must exist since migration 0006).
        conn.execute(
            "INSERT INTO grading.marking_table_snapshot (id, site_id, moodle_course_id, "
            "assignment_idnumber, table_hash, parsed) VALUES (%s, 'moodle53', 6, "
            "'week-2-project', %s, '{}'::jsonb)",
            [uuid.UUID(int=8), "b" * 64],
        )
        conn.execute(
            "INSERT INTO grading.submission_version (id, site_id, moodle_course_id, "
            "assignment_idnumber, learner_ref, version_key, moodle_snapshot, "
            "marking_table_snapshot_id) VALUES (%s, 'moodle53', 6, 'week-2-project', 21, "
            "'0:1', '{}'::jsonb, %s)",
            [uuid.UUID(int=7), uuid.UUID(int=8)],
        )
        yield conn
        conn.execute("DELETE FROM grading.job")
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def queue(database: Any) -> JobQueue:
    database.execute("DELETE FROM grading.job")
    database.execute("DELETE FROM grading.worker_heartbeat")
    database.execute("DELETE FROM shared.audit_log")
    return JobQueue(database, SETTINGS)


def fetch(key: str = "fetch:moodle53:6:84:r1", **change: Any) -> JobRequest:
    values: dict[str, Any] = {
        "run_id": uuid.UUID(int=1),
        "type": "fetch",
        "site_id": "moodle53",
        "moodle_course_id": 6,
        "idempotency_key": key,
        "payload": {"assignment": 84},
    } | change
    return JobRequest(**values)


def write(key: str = "write:v1:e1") -> JobRequest:
    return fetch(key, type="write", version_id=uuid.UUID(int=7), payload={})


def _expire(database: Any, job: Job) -> None:
    database.execute(
        "UPDATE grading.job SET lease_expires_at = now() - interval '1 second' "
        "WHERE id = %s",
        [job.id],
    )


def _row(database: Any, job: Job) -> tuple[Any, ...]:
    return database.execute(
        "SELECT status, attempts, lease_owner, error_code, finished_at IS NOT NULL "
        "FROM grading.job WHERE id = %s",
        [job.id],
    ).fetchone()


# --- queue ---------------------------------------------------------------------------------------


def test_a_job_is_queued_with_the_settings_attempts(queue: JobQueue) -> None:
    job = queue.enqueue(fetch())
    assert (job.type, job.status, job.attempts, job.max_attempts) == (
        "fetch",
        "queued",
        0,
        3,
    )
    assert job.payload == {"assignment": 84}


def test_queuing_the_same_key_returns_the_existing_job(queue: JobQueue) -> None:
    first = queue.enqueue(fetch())
    again = queue.enqueue(fetch(payload={"assignment": 99}))
    assert again.id == first.id and again.payload == {"assignment": 84}


def test_a_write_job_is_queued_to_run_once(queue: JobQueue) -> None:
    assert queue.enqueue(write()).max_attempts == 1


def test_a_job_can_be_queued_to_run_later(queue: JobQueue) -> None:
    queue.enqueue(fetch(run_after_s=60))
    assert queue.claim("fetch-1", ["fetch"]) is None


# --- claim ---------------------------------------------------------------------------------------


def test_a_claim_takes_the_due_job_and_holds_a_lease(
    queue: JobQueue, database: Any
) -> None:
    queued = queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None and job.id == queued.id
    assert (job.status, job.attempts, job.lease_owner) == ("running", 1, "fetch-1")
    expires = database.execute(
        "SELECT lease_expires_at - now() FROM grading.job WHERE id = %s", [job.id]
    ).fetchone()[0]
    assert 110 <= expires.total_seconds() <= 120
    assert queue.claim("fetch-2", ["fetch"]) is None  # nothing else is due


def test_a_claim_takes_only_the_types_asked_for(queue: JobQueue) -> None:
    queue.enqueue(write())
    assert queue.claim("fetch-1", ["fetch"]) is None
    job = queue.claim("write-1", ["write"])
    assert job is not None and job.type == "write"


def test_the_oldest_due_job_is_claimed_first(queue: JobQueue, database: Any) -> None:
    later = queue.enqueue(fetch("fetch:a"))
    older = queue.enqueue(fetch("fetch:b"))
    database.execute(
        "UPDATE grading.job SET run_after = now() - interval '1 hour' WHERE id = %s",
        [older.id],
    )
    first = queue.claim("fetch-1", ["fetch"])
    assert first is not None and first.id == older.id
    second = queue.claim("fetch-1", ["fetch"])
    assert second is not None and second.id == later.id


def test_a_job_locked_by_another_worker_is_skipped_not_waited_for(
    queue: JobQueue, database: Any
) -> None:
    """While one connection holds the row lock of the oldest job (a worker in the middle of its
    claim), another worker takes the next job at once."""
    locked = queue.enqueue(fetch("fetch:a"))
    database.execute(
        "UPDATE grading.job SET run_after = now() - interval '1 hour' WHERE id = %s",
        [locked.id],
    )
    free = queue.enqueue(fetch("fetch:b"))
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as other_conn:
        other = JobQueue(other_conn, SETTINGS)
        with database.transaction():
            database.execute(
                "SELECT id FROM grading.job WHERE id = %s FOR UPDATE", [locked.id]
            )
            other_conn.execute("SET lock_timeout = '2s'")  # a wait would fail, not hang
            taken = other.claim("fetch-2", ["fetch"])
            assert taken is not None and taken.id == free.id
            assert other.claim("fetch-2", ["fetch"]) is None
        later = other.claim("fetch-2", ["fetch"])
        assert later is not None and later.id == locked.id


def test_an_expired_lease_returns_the_job_to_the_pool(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(fetch())
    held = queue.claim("fetch-1", ["fetch"])
    assert held is not None
    _expire(database, held)
    again = queue.claim("fetch-2", ["fetch"])
    assert again is not None and again.id == held.id
    assert (again.attempts, again.lease_owner) == (2, "fetch-2")
    # The first worker lost its lease: it can neither extend nor finish the job.
    assert not queue.extend_lease(held)
    assert not queue.finish(held)


def test_an_expired_job_with_no_attempts_left_fails(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(fetch())
    for worker in (
        "fetch@tools-1#attempt-1",
        "fetch@tools-1#attempt-2",
        "fetch@tools-1#attempt-3",
    ):
        job = queue.claim(worker, ["fetch"])
        assert job is not None
        _expire(database, job)
    assert queue.claim("fetch@tools-1#attempt-4", ["fetch"]) is None
    assert _row(database, job) == ("failed", 3, None, "attempts_exhausted", True)
    assert database.execute(
        "SELECT module, actor, action, object_ids FROM shared.audit_log"
    ).fetchone() == (
        "grading",
        "system:grading-fetch",
        "job.failed",
        {
            "job": str(job.id),
            "site": "moodle53",
            "course": 6,
            "attempt": 3,
            "error": "attempts_exhausted",
        },
    )


def test_an_expired_write_is_never_claimed_again(
    queue: JobQueue, database: Any
) -> None:
    """Design §5.3, §10.1; B4 R8, R11: the mentor decides, never a retry."""
    queue.enqueue(write())
    job = queue.claim("write-1", ["write"])
    assert job is not None
    _expire(database, job)
    assert queue.claim("write-2", ["write"]) is None
    assert _row(database, job) == ("running", 1, "write-1", None, False)


# --- lease, finish, fail -------------------------------------------------------------------------


def test_the_lease_holder_extends_its_lease(queue: JobQueue, database: Any) -> None:
    queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None
    database.execute(
        "UPDATE grading.job SET lease_expires_at = now() + interval '5 seconds' "
        "WHERE id = %s",
        [job.id],
    )
    assert queue.extend_lease(job)
    assert not queue.extend_lease(replace(job, lease_owner="fetch-2"))
    left = database.execute(
        "SELECT lease_expires_at - now() FROM grading.job WHERE id = %s", [job.id]
    ).fetchone()[0]
    assert left.total_seconds() > 100


def test_finish_marks_the_job_done_and_drops_the_lease(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None
    assert not queue.finish(replace(job, lease_owner="fetch-2"))
    assert queue.finish(job)
    assert _row(database, job) == ("done", 1, None, None, True)
    assert not queue.finish(job)  # once


def test_a_failure_with_a_retry_queues_the_job_again_later(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None
    assert queue.fail(job, "moodle_unreachable", retry_after_s=30)
    assert _row(database, job) == ("queued", 1, None, "moodle_unreachable", False)
    assert queue.claim("fetch-1", ["fetch"]) is None  # not due for 30 s


def test_a_failure_without_a_retry_or_attempts_left_is_final(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None
    assert queue.fail(job, "course_not_found")
    assert _row(database, job) == ("failed", 1, None, "course_not_found", True)

    queue.enqueue(fetch("fetch:b"))
    for _ in range(3):
        job = queue.claim("fetch-1", ["fetch"])
        assert job is not None
        database.execute(
            "UPDATE grading.job SET run_after = now() WHERE id = %s", [job.id]
        )
        assert queue.fail(job, "moodle_unreachable", retry_after_s=0)
    assert _row(database, job)[0] == "failed"


def test_a_write_is_never_queued_again_after_a_failure(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(write())
    job = queue.claim("write-1", ["write"])
    assert job is not None
    assert queue.fail(job, "moodle_unreachable", retry_after_s=30)
    assert _row(database, job) == ("failed", 1, None, "moodle_unreachable", True)


def test_only_the_lease_holder_can_fail_a_job(queue: JobQueue) -> None:
    queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None
    assert not queue.fail(replace(job, lease_owner="fetch-2"), "x")


# --- fencing: a claim acts only on its own attempt, before its lease expires (review on #406) ---


def _reclaimed_by_the_same_name(queue: JobQueue, database: Any) -> tuple[Job, Job]:
    """Two processes both called "fetch": the first's lease expires, the second claims again."""
    queue.enqueue(fetch())
    stale = queue.claim("fetch", ["fetch"])
    assert stale is not None
    _expire(database, stale)
    current = queue.claim("fetch", ["fetch"])
    assert current is not None and current.id == stale.id
    assert (stale.attempts, current.attempts) == (1, 2)
    return stale, current


def test_a_stale_claim_cannot_finish_the_newer_attempt(
    queue: JobQueue, database: Any
) -> None:
    stale, current = _reclaimed_by_the_same_name(queue, database)
    assert not queue.finish(stale)
    assert _row(database, current) == ("running", 2, "fetch", None, False)
    assert queue.finish(current)


def test_a_stale_claim_cannot_fail_or_extend_the_newer_attempt(
    queue: JobQueue, database: Any
) -> None:
    stale, current = _reclaimed_by_the_same_name(queue, database)
    before = database.execute(
        "SELECT lease_expires_at FROM grading.job WHERE id = %s", [current.id]
    ).fetchone()
    assert not queue.fail(stale, "moodle_unreachable", retry_after_s=0)
    assert not queue.extend_lease(stale)
    after = database.execute(
        "SELECT lease_expires_at FROM grading.job WHERE id = %s", [current.id]
    ).fetchone()
    assert before == after
    assert _row(database, current) == ("running", 2, "fetch", None, False)


def test_an_expired_lease_changes_nothing_before_the_job_is_claimed_again(
    queue: JobQueue, database: Any
) -> None:
    queue.enqueue(fetch())
    job = queue.claim("fetch-1", ["fetch"])
    assert job is not None
    _expire(database, job)
    assert not queue.extend_lease(job)
    assert not queue.finish(job)
    assert not queue.fail(job, "moodle_unreachable", retry_after_s=0)
    assert _row(database, job) == ("running", 1, "fetch-1", None, False)
    again = queue.claim("fetch-2", ["fetch"])
    assert again is not None and again.attempts == 2


# --- heartbeat -----------------------------------------------------------------------------------


def test_a_heartbeat_is_one_row_per_worker_and_host(
    queue: JobQueue, database: Any
) -> None:
    queue.heartbeat("fetch", "tools-1")
    database.execute(
        "UPDATE grading.worker_heartbeat SET last_seen = now() - interval '1 hour'"
    )
    queue.heartbeat("fetch", "tools-1")
    queue.heartbeat("fetch", "tools-2")
    rows = database.execute(
        "SELECT worker, host, now() - last_seen < interval '1 minute' "
        "FROM grading.worker_heartbeat ORDER BY host"
    ).fetchall()
    assert rows == [("fetch", "tools-1", True), ("fetch", "tools-2", True)]

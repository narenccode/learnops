"""The fetch job on PostgreSQL 16 (FR-G-01, FR-G-08 foundation; design §5.1, §5.2, §5.4; §13 row 15;
T02, T20).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Moodle is the scripted fake of test_fetch_cli.py. Test data only.
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_fetch_cli import ENV, FakeMoodle, submission

from grading.jobs.fetch_job import fetch_course, fetch_handler
from grading.jobs.queue import JobQueue, JobRequest, QueueSettings
from grading.jobs.runner import Runner
from moodle_ws import MoodleClient, MoodleUnreachable, load_site

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]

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
        for table in (
            "job",
            "submission_version",
            "marking_table_snapshot",
            "assignment_key",
        ):
            conn.execute(f"DELETE FROM grading.{table}")  # noqa: S608 - fixed names
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    for table in (
        "grading.job",
        "grading.submission_version",
        "grading.marking_table_snapshot",
        "grading.assignment_key",
        "grading.worker_heartbeat",
        "shared.audit_log",
    ):
        database.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    return database


def confirm(db: Any, cmid: int = 84, idnumber: str = "week-2-project") -> None:
    db.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES ('moodle53', 6, %s, %s, 'mentor-sub-1')",
        (cmid, idnumber),
    )


def connect() -> Any:
    assert psycopg is not None
    return psycopg.connect(URL, autocommit=True)


def fetch(db: Any, moodle: FakeMoodle) -> Any:
    client = MoodleClient(load_site("moodle53", ENV), moodle)
    return fetch_course(client, db, "moodle53", 6)


def versions(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT assignment_idnumber, learner_ref, version_key, state, moodle_snapshot "
        "FROM grading.submission_version ORDER BY learner_ref, version_key"
    ).fetchall()


# --- what a fetch stores (design §5.1, §5.2, §5.4) ----------------------------------------------


def test_a_confirmed_assignment_stores_its_table_and_submitted_versions(
    db: Any,
) -> None:
    confirm(db)
    summary = fetch(db, FakeMoodle())
    assert (summary.stored, summary.already_stored, summary.not_confirmed) == (1, 0, 0)
    ((idnumber, learner, key, state, snapshot),) = versions(db)
    # Learner 22 is "new" (not submitted) and is not stored; 21 is, under the B1 idnumber.
    assert (idnumber, learner, key, state) == (
        "week-2-project",
        21,
        "0:1795610928",
        "fetched",
    )
    assert snapshot == {
        "attempt_number": 0,
        "time_modified": 1795610928,
        "status": "submitted",
        "grading_status": "notmarked",
        "parts": {"repository": "found", "demo": "found", "report": "found"},
        "cmid": 84,
    }
    stored = repr(db.execute("SELECT * FROM grading.submission_version").fetchall())
    assert "example.org" not in stored and "private reflection" not in stored  # no text
    parsed = db.execute("SELECT parsed FROM grading.marking_table_snapshot").fetchone()[
        0
    ]
    assert [c["points"] for c in parsed["criteria"]] == [6, 4]


def test_an_unconfirmed_assignment_is_counted_and_nothing_of_it_is_read(
    db: Any,
) -> None:
    moodle = FakeMoodle()
    summary = fetch(db, moodle)
    assert (summary.stored, summary.not_confirmed) == (0, 1)
    assert "mod_assign_get_submissions" not in moodle.functions
    assert versions(db) == []
    assert (
        db.execute("SELECT count(*) FROM grading.marking_table_snapshot").fetchone()[0]
        == 0
    )


def test_the_same_version_is_stored_once_and_a_resubmission_is_a_new_row(
    db: Any,
) -> None:
    confirm(db)
    fetch(db, FakeMoodle())
    again = fetch(db, FakeMoodle())
    assert (again.stored, again.already_stored) == (0, 1)
    resubmitted = submission(21) | {"attemptnumber": 1, "timemodified": 1795700000}
    newer = fetch(db, FakeMoodle(rows=[resubmitted]))
    assert newer.stored == 1
    assert [row[2] for row in versions(db)] == ["0:1795610928", "1:1795700000"]
    # One table, one snapshot, used by both versions.
    assert (
        db.execute("SELECT count(*) FROM grading.marking_table_snapshot").fetchone()[0]
        == 1
    )


def test_two_fetches_at_once_store_each_version_once(db: Any) -> None:
    confirm(db)
    results: list[Any] = []

    def one() -> None:
        with connect() as own:
            results.append(fetch(own, FakeMoodle()))

    threads = [threading.Thread(target=one) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert sorted(r.stored for r in results) == [0, 1]
    assert len(versions(db)) == 1


# --- the worker runs a queued fetch (T02, T20) --------------------------------------------------


def queue_fetch(db: Any) -> uuid.UUID:
    queue = JobQueue(db, QueueSettings())
    return queue.enqueue(
        JobRequest(uuid.uuid4(), "fetch", "moodle53", 6, "fetch:moodle53:6:test")
    ).id


def run_worker(moodle: FakeMoodle, db: Any) -> str:
    worker = Runner(
        "fetch",
        {"fetch": fetch_handler(connect, lambda: moodle, ENV)},
        connect,
        QueueSettings(),
        host="tools-1",
        idle_s=0.05,
    )
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    status = ""
    while time.monotonic() < deadline:
        status = db.execute("SELECT status FROM grading.job").fetchone()[0]
        if status != "running" and (status != "queued" or moodle.functions):
            break
        time.sleep(0.05)
    worker.stop.set()
    thread.join(10)
    return str(status)


def test_the_worker_runs_a_queued_fetch_and_stores_it(db: Any) -> None:
    confirm(db)
    queue_fetch(db)
    assert run_worker(FakeMoodle(), db) == "done"
    assert len(versions(db)) == 1


def test_moodle_unreachable_queues_the_fetch_again_with_its_code(db: Any) -> None:
    confirm(db)
    queue_fetch(db)
    assert run_worker(FakeMoodle(failure=MoodleUnreachable("x")), db) == "queued"
    row = db.execute("SELECT error_code, attempts FROM grading.job").fetchone()
    assert row == ("moodle_unreachable", 1)
    assert versions(db) == []

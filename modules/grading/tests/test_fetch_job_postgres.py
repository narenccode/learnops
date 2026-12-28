"""The fetch job, `grading fetch` queuing and the worker command on PostgreSQL 16 (FR-G-01, FR-G-08
foundation; design §5.1, §5.2, §5.4, §6.2; §13 row 15; T02, T20).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Moodle is the scripted fake of test_fetch_cli.py. Test data only.
"""

from __future__ import annotations

import io
import os
import threading
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_fetch_cli import (
    BASE,
    ENV,
    FILE_PATH,
    REPORT_TEXT,
    FakeMoodle,
    submission,
    with_report_file,
)

from grading.cli import main as grading_main
from grading.excerpts import EMAIL_REMOVED, ExcerptSettings
from grading.similarity.fingerprint import Fingerprint, Method, report_fingerprint
from grading.similarity.settings import SimilaritySettings
from grading.jobs.fetch_job import fetch_course, fetch_handler
from grading.jobs.queue import JobQueue, JobRequest, QueueSettings
from grading.jobs.runner import JobContext, Runner
from grading.worker import main as worker_main
from moodle_ws import MoodleClient, MoodleUnreachable, load_site

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
DB_ENV = {**ENV, "GRADING_DATABASE_URL": URL}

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
            "submission_excerpt",
            "similarity_flag",
            "similarity_fingerprint",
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
        "grading.submission_excerpt",
        "grading.similarity_flag",
        "grading.similarity_fingerprint",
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
    assert versions(db)[0][3] == "fetched"
    resubmitted = submission(21) | {"attemptnumber": 1, "timemodified": 1795700000}
    newer = fetch(db, FakeMoodle(rows=[resubmitted]))
    assert newer.stored == 1
    stored = versions(db)
    assert [(row[2], row[3]) for row in stored] == [
        ("0:1795610928", "stale"),
        ("1:1795700000", "fetched"),
    ]
    # One table, one snapshot, used by both versions.
    assert (
        db.execute("SELECT count(*) FROM grading.marking_table_snapshot").fetchone()[0]
        == 1
    )


def test_a_late_older_snapshot_is_kept_stale_and_does_not_start_checks(db: Any) -> None:
    confirm(db)
    latest = submission(21) | {"attemptnumber": 1, "timemodified": 1795700000}
    assert fetch(db, FakeMoodle(rows=[latest])).stored == 1
    runs_before = db.execute("SELECT count(*) FROM grading.check_run").fetchone()[0]

    older = fetch(db, FakeMoodle(rows=[submission(21)]))

    assert older.stored == 1
    stored = versions(db)
    assert [(row[2], row[3]) for row in stored] == [
        ("0:1795610928", "stale"),
        ("1:1795700000", "fetched"),
    ]
    assert (
        db.execute("SELECT count(*) FROM grading.check_run").fetchone()[0]
        == runs_before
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


def test_concurrent_different_versions_leave_only_the_latest_current(db: Any) -> None:
    confirm(db)
    ready = threading.Barrier(2)
    older = submission(21)
    newer = submission(21) | {"attemptnumber": 1, "timemodified": 1795700000}
    errors: list[Exception] = []

    class SynchronizedMoodle(FakeMoodle):
        def call(self, settings: Any, function: str, params: Any) -> Any:
            result = super().call(settings, function, params)
            if function == "mod_assign_get_submissions":
                ready.wait(timeout=20)
            return result

    def one(rows: list[dict[str, Any]]) -> None:
        try:
            with connect() as own:
                fetch(own, SynchronizedMoodle(rows=rows))
        except Exception as error:  # noqa: BLE001 - surface thread failures in the test
            errors.append(error)

    threads = [
        threading.Thread(target=one, args=([older],)),
        threading.Thread(target=one, args=([newer],)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(25)
    assert not any(thread.is_alive() for thread in threads)
    assert errors == []
    assert [(row[2], row[3]) for row in versions(db)] == [
        ("0:1795610928", "stale"),
        ("1:1795700000", "fetched"),
    ]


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
        status = db.execute(
            "SELECT status FROM grading.job WHERE type = 'fetch'"
        ).fetchone()[0]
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


# --- `grading fetch` queues a job (design §6.2) -------------------------------------------------


def run_cli(moodle: FakeMoodle) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = grading_main(
        BASE, environ=DB_ENV, transport=lambda: moodle, out=out, err=err
    )
    return code, out.getvalue(), err.getvalue()


def test_grading_fetch_reuses_an_active_job_and_queues_a_new_run_once_done(
    db: Any,
) -> None:
    code, out, err = run_cli(FakeMoodle())
    assert (code, err) == (0, "") and "Queued fetch job" in out
    code, out, _ = run_cli(FakeMoodle())
    assert code == 0 and "is already queued" in out  # still queued: the same job
    db.execute("UPDATE grading.job SET status = 'done', finished_at = now()")
    code, out, _ = run_cli(FakeMoodle())
    assert (
        code == 0 and "Queued fetch job" in out
    )  # finished: a new run (review on #420)
    rows = db.execute(
        "SELECT idempotency_key, requested_by, status FROM grading.job ORDER BY created_at"
    ).fetchall()
    assert [(r[1], r[2]) for r in rows] == [
        ("cli:grading-fetch", "done"),
        ("cli:grading-fetch", "queued"),
    ]
    # Design §5.3: fetch:<site>:<course>:<assignment>:<run>, `all` for a whole course.
    assert all(r[0].startswith("fetch:moodle53:6:all:") for r in rows)
    assert rows[0][0] != rows[1][0]


def test_grading_fetch_of_an_unknown_course_queues_nothing(db: Any) -> None:
    code, _, err = run_cli(FakeMoodle(course_found=False))
    assert code == 2 and "not found" in err
    assert db.execute("SELECT count(*) FROM grading.job").fetchone()[0] == 0


# --- `python -m grading.worker fetch` (design §6.2) ---------------------------------------------


def run_worker_cli(
    *args: str, moodle: FakeMoodle | None = None, env: Any = None
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stop = threading.Event()
    stop.set()  # a normal run ends at once
    code = worker_main(
        ["fetch", *args],
        environ=DB_ENV if env is None else env,
        transport=lambda: moodle or FakeMoodle(),
        out=out,
        err=err,
        stop=stop,
    )
    return code, out.getvalue(), err.getvalue()


def test_dry_run_lists_the_jobs_it_would_claim_and_claims_nothing(db: Any) -> None:
    job_id = queue_fetch(db)
    code, out, _ = run_worker_cli("--dry-run")
    assert code == 0 and "1 fetch job(s) would be claimed" in out and str(job_id) in out
    assert db.execute("SELECT status, attempts FROM grading.job").fetchone() == (
        "queued",
        0,
    )


def test_check_is_ok_when_moodle_shows_the_queued_course_and_1_when_not(
    db: Any,
) -> None:
    queue_fetch(db)
    code, out, _ = run_worker_cli("--check")
    assert code == 0 and "OK" in out
    code, _, err = run_worker_cli("--check", moodle=FakeMoodle(course_found=False))
    assert code == 1 and "was not found" in err
    code, _, err = run_worker_cli(
        "--check", moodle=FakeMoodle(failure=MoodleUnreachable("x"))
    )
    assert code == 1 and "faketoken" not in err


def test_a_normal_run_starts_and_stops_cleanly(db: Any) -> None:
    code, _, _ = run_worker_cli()
    assert code == 0


# --- the worker's connections time out (review on #413) -----------------------------------------


def test_the_workers_connections_cancel_a_query_that_runs_too_long(db: Any) -> None:
    from grading.worker import STATEMENT_TIMEOUT_MS, connect_database

    with connect_database(URL) as conn:
        shown = conn.execute("SHOW statement_timeout").fetchone()[0]
    assert shown == f"{STATEMENT_TIMEOUT_MS // 1000}s"


def test_a_fetch_whose_query_hangs_is_tried_again_instead_of_holding_the_worker(
    db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from grading import worker
    from grading.jobs.runner import JobContext, Retry

    monkeypatch.setattr(worker, "STATEMENT_TIMEOUT_MS", 300)
    confirm(db)
    job = JobQueue(db, QueueSettings()).enqueue(
        JobRequest(uuid.uuid4(), "fetch", "moodle53", 6, "fetch:moodle53:6:hang")
    )
    handler = fetch_handler(
        lambda: worker.connect_database(URL), lambda: FakeMoodle(), ENV
    )
    raised: list[BaseException] = []

    def run() -> None:
        try:
            handler(JobContext(job, threading.Event()))
        except BaseException as error:  # noqa: BLE001 - kept for the assertion below
            raised.append(error)

    with connect() as blocker:
        # Another session holds the table, so the fetch's first query waits on it.
        blocker.execute("BEGIN")
        blocker.execute("LOCK TABLE grading.assignment_key IN ACCESS EXCLUSIVE MODE")
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(5)
        finished = not thread.is_alive()
        blocker.execute(
            "ROLLBACK"
        )  # lets a hung query go, so the test never leaves one behind
    thread.join(5)
    assert finished, "the query hung: no statement timeout"
    assert len(raised) == 1 and isinstance(raised[0], Retry)
    assert raised[0].code == "database_unavailable"


# --- the report excerpt (PRD C3.5 "What is kept"; design §9.4, §9.5; E6, SEC-07) ----------------


def excerpts(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT v.learner_ref, e.source, e.text, e.truncated, "
        "round(extract(epoch FROM e.expires_at - e.created_at) / 86400) "
        "FROM grading.submission_excerpt e JOIN grading.submission_version v ON v.id = e.version_id "
        "ORDER BY v.learner_ref"
    ).fetchall()


def test_a_new_version_keeps_its_report_excerpt_for_30_days(db: Any) -> None:
    confirm(db)
    fetch(db, FakeMoodle())
    assert excerpts(db) == [(21, "report", "a private reflection", False, 30)]
    # The text is in the excerpt only: never in the version's snapshot.
    assert "private" not in repr(versions(db))


def test_a_report_file_is_kept_as_its_excerpt(db: Any) -> None:
    confirm(db)
    moodle = FakeMoodle(rows=[with_report_file(21)])
    moodle.files[FILE_PATH] = REPORT_TEXT.encode()
    fetch(db, moodle)
    assert excerpts(db) == [(21, "report", REPORT_TEXT, False, 30)]


def test_the_excerpt_is_scrubbed_then_cut_and_marked_truncated(db: Any) -> None:
    confirm(db)
    row = submission(21)
    long = "Write to asha@example.org. " + "word " * 40
    row["plugins"][0]["editorfields"][0]["text"] = (
        f"<p>Repository: https://example.org/r</p><p>Demo: https://example.org/d</p><p>Report: {long}</p>"
    )
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle(rows=[row]))
    fetch_course(client, db, "moodle53", 6, excerpt_settings=ExcerptSettings(7, 60))
    ((_, _, text, truncated, days),) = excerpts(db)
    assert text.startswith(f"Write to {EMAIL_REMOVED}.") and "example.org" not in text
    assert (len(text), truncated, days) == (60, True, 7)


def test_no_report_no_excerpt_and_a_known_version_adds_none(db: Any) -> None:
    confirm(db)
    moodle = FakeMoodle(rows=[with_report_file(21)])  # Moodle cannot find the file
    fetch(db, moodle)
    assert excerpts(db) == []
    # The fetch queued the version's draft (design §5.3): its job goes first.
    db.execute("DELETE FROM grading.job WHERE version_id IS NOT NULL")
    db.execute("DELETE FROM grading.submission_version")
    fetch(db, FakeMoodle())
    fetch(db, FakeMoodle())  # the same version again: stored once, one excerpt
    assert len(excerpts(db)) == 1


def test_the_worker_reads_the_retention_setting(db: Any) -> None:
    confirm(db)
    handler = fetch_handler(connect, FakeMoodle, {**ENV, "GRADING_RETENTION_DAYS": "3"})
    queue = JobQueue(db, QueueSettings())
    queue.enqueue(
        JobRequest(uuid.uuid4(), "fetch", "moodle53", 6, "fetch:moodle53:6:all:t1")
    )
    job = queue.claim("test-worker", ["fetch"])
    assert job is not None
    handler(JobContext(job, threading.Event()))
    assert [row[4] for row in excerpts(db)] == [3]


def test_a_wrong_retention_setting_stops_the_worker_at_the_start(db: Any) -> None:
    code, _, err = run_worker_cli(env={**DB_ENV, "GRADING_RETENTION_DAYS": "0"})
    assert code != 0 and "GRADING_RETENTION_DAYS" in err


# --- report fingerprints (FR-G-04; design §3.1) -------------------------------------------------


def fingerprints(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT v.learner_ref, f.kind, f.method_version, f.status, f.fingerprint "
        "FROM grading.similarity_fingerprint f "
        "JOIN grading.submission_version v ON v.id = f.version_id ORDER BY v.learner_ref"
    ).fetchall()


def test_a_report_is_fingerprinted_from_its_full_text_and_only_hashes_are_stored(
    db: Any,
) -> None:
    confirm(db)
    moodle = FakeMoodle(rows=[with_report_file(21)])
    moodle.files[FILE_PATH] = REPORT_TEXT.encode()
    fetch(db, moodle)
    ((learner, kind, method, status, stored),) = fingerprints(db)
    assert (learner, kind, method, status) == (21, "report", "winnow1-k7-w4", "ok")
    assert Fingerprint.from_json(stored) == report_fingerprint(
        REPORT_TEXT, Method(7, 4)
    )
    assert "queue" not in repr(stored) and "private" not in repr(
        stored
    )  # never the text


def test_the_fingerprint_uses_the_whole_report_not_the_capped_excerpt(db: Any) -> None:
    confirm(db)
    long = " ".join(f"word{i}" for i in range(60))
    moodle = FakeMoodle(rows=[with_report_file(21, size=len(long.encode()))])
    moodle.files[FILE_PATH] = long.encode()
    client = MoodleClient(load_site("moodle53", ENV), moodle)
    fetch_course(client, db, "moodle53", 6, excerpt_settings=ExcerptSettings(30, 60))
    ((_, _, _, _, stored),) = fingerprints(db)
    assert Fingerprint.from_json(stored) == report_fingerprint(long, Method(7, 4))
    assert excerpts(db)[0][3] is True  # the excerpt was cut; the fingerprint was not


def test_a_report_too_short_for_one_shingle_is_not_checked(db: Any) -> None:
    confirm(db)
    fetch(db, FakeMoodle())  # "a private reflection": three words, k is 7
    assert [row[1:] for row in fingerprints(db)] == [
        ("report", "winnow1-k7-w4", "not_checked", {})
    ]


def test_no_report_no_fingerprint_and_a_known_version_adds_none(db: Any) -> None:
    confirm(db)
    fetch(db, FakeMoodle(rows=[with_report_file(21)]))  # Moodle cannot find the file
    assert fingerprints(db) == []
    db.execute("DELETE FROM grading.job WHERE version_id IS NOT NULL")
    db.execute("DELETE FROM grading.submission_version")
    fetch(db, FakeMoodle())
    fetch(db, FakeMoodle())  # the same version again: stored once, one fingerprint
    assert len(fingerprints(db)) == 1


def test_the_method_settings_name_the_stored_method_version(db: Any) -> None:
    confirm(db)
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle())
    fetch_course(
        client, db, "moodle53", 6, similarity_settings=SimilaritySettings(Method(3, 2))
    )
    assert [row[2:4] for row in fingerprints(db)] == [("winnow1-k3-w2", "ok")]


def test_the_worker_reads_the_similarity_settings(db: Any) -> None:
    confirm(db)
    handler = fetch_handler(connect, FakeMoodle, {**ENV, "GRADING_SIMILARITY_K": "3"})
    queue = JobQueue(db, QueueSettings())
    queue.enqueue(
        JobRequest(uuid.uuid4(), "fetch", "moodle53", 6, "fetch:moodle53:6:all:t1")
    )
    job = queue.claim("test-worker", ["fetch"])
    assert job is not None
    handler(JobContext(job, threading.Event()))
    assert [row[2] for row in fingerprints(db)] == ["winnow1-k3-w4"]


def test_a_wrong_similarity_setting_stops_the_worker_at_the_start(db: Any) -> None:
    code, _, err = run_worker_cli(env={**DB_ENV, "GRADING_SIMILARITY_K": "2"})
    assert code != 0 and "GRADING_SIMILARITY_K" in err


def test_a_new_version_queues_its_cohorts_similarity_once_and_a_refetch_none(
    db: Any,
) -> None:
    confirm(db)
    fetch(db, FakeMoodle())
    fetch(db, FakeMoodle())  # nothing new: the cohort did not change
    rows = db.execute(
        "SELECT idempotency_key, payload FROM grading.job WHERE type = 'similarity'"
    ).fetchall()
    assert len(rows) == 1
    key, payload = rows[0]
    assert key.startswith("similarity:moodle53:6:week-2-project:winnow1-k7-w4:")
    assert payload == {"assignment": "week-2-project"}

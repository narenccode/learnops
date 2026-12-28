"""The http_check job on PostgreSQL 16 (FR-G-02; design §5.2, §5.3, §9.3; §13 row 16; T33).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Moodle is the scripted fake of test_fetch_cli.py with a marking table that has an http_ok
check; the demo link is never requested: the check is a fake. Test data only.
"""

from __future__ import annotations

import io
import os
import threading
import time
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
from test_fetch_cli import ENV, FakeMoodle, assignment, submission

from contracts import Check, Criterion, MarkingTable, render_marking_table_html
from grading.http_ok import HttpOkResult
from grading.jobs.fetch_job import fetch_course
from grading.jobs.http_check_job import http_check_handler
from grading.jobs.queue import QueueSettings
from grading.jobs.runner import Runner
from grading.worker import main as worker_main
from moodle_ws import MoodleClient, SiteSettings, load_site

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def table_html(with_http_ok: bool = True) -> str:
    checks = (Check("http_ok", "demo_url"),) if with_http_ok else ()
    html = render_marking_table_html(
        MarkingTable(
            "table",
            (
                Criterion("Working demo", 6, "The demo link opens the app.", checks),
                Criterion("Report", 4, "The report explains two choices.", ()),
            ),
            10,
        ),
        10,
    ).html
    assert html is not None
    return html


class Moodle(FakeMoodle):
    """The fake of test_fetch_cli.py, with this file's marking table."""

    def __init__(self, with_http_ok: bool = True, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.intro = f"<p>task</p>{table_html(with_http_ok)}"

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        if function == "mod_assign_get_assignments":
            self.functions.append(function)
            return {
                "courses": [
                    {"id": 6, "assignments": [assignment(32, 84, intro=self.intro)]}
                ],
                "warnings": [],
            }
        return super().call(settings, function, params)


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
        _empty(conn)
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


def _empty(conn: Any) -> None:
    for table in (
        "grading.submission_check",
        "grading.check_run",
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
        conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names


@pytest.fixture
def db(database: Any) -> Any:
    _empty(database)
    database.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES ('moodle53', 6, 84, 'week-2-project', 'mentor-sub-1')"
    )
    return database


def connect() -> Any:
    assert psycopg is not None
    return psycopg.connect(URL, autocommit=True)


def fetch(db: Any, moodle: FakeMoodle) -> Any:
    return fetch_course(
        MoodleClient(load_site("moodle53", ENV), moodle), db, "moodle53", 6
    )


def http_jobs(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT idempotency_key, version_id, payload, status FROM grading.job "
        "WHERE type = 'http_check'"
    ).fetchall()


# --- the fetch starts the checks of a new version -----------------------------------------------


def test_a_new_version_gets_a_check_run_and_an_http_check_job(db: Any) -> None:
    fetch(db, Moodle())
    (version,) = db.execute("SELECT id FROM grading.submission_version").fetchone()
    (run,) = db.execute(
        "SELECT id FROM grading.check_run WHERE version_id = %s", [version]
    ).fetchone()
    ((key, job_version, payload, status),) = http_jobs(db)
    assert key == f"http_check:{version}:{run}"  # design §5.3
    assert (job_version, status) == (version, "queued")
    assert payload == {
        "check_run": str(run),
        "demo_url": "https://example.org/d21",
        "checks": [{"key": "1.1", "arg": "demo_url"}],
    }
    # The link is only in the job's payload: no table holds it.
    stored = repr(db.execute("SELECT * FROM grading.submission_version").fetchall())
    stored += repr(db.execute("SELECT * FROM grading.check_run").fetchall())
    assert "example.org" not in stored


def test_a_table_without_http_ok_starts_no_check(db: Any) -> None:
    fetch(db, Moodle(with_http_ok=False))
    assert db.execute("SELECT count(*) FROM grading.check_run").fetchone()[0] == 0
    assert http_jobs(db) == []


def test_a_submission_without_a_demo_link_fails_the_check_at_once(db: Any) -> None:
    row = submission(21)
    text = "<p>Repository: https://example.org/r21</p><p>Report: a short private reflection</p>"
    row["plugins"][0]["editorfields"][0]["text"] = text
    fetch(db, Moodle(rows=[row]))
    assert http_jobs(db) == []  # nothing to request
    checks = db.execute(
        "SELECT check_key, check_name, check_arg, result, reason_code, learner_originated "
        "FROM grading.submission_check"
    ).fetchall()
    assert checks == [("1.1", "http_ok", "demo_url", "fail", "field_missing", False)]


def test_the_same_version_fetched_again_starts_no_second_run(db: Any) -> None:
    fetch(db, Moodle())
    fetch(db, Moodle())
    assert db.execute("SELECT count(*) FROM grading.check_run").fetchone()[0] == 1
    assert len(http_jobs(db)) == 1


# --- the http_check worker runs the job (T33) ---------------------------------------------------


def run_worker(db: Any, result: HttpOkResult) -> list[object]:
    asked: list[object] = []

    def check(url: object) -> HttpOkResult:
        asked.append(url)
        return result

    worker = Runner(
        "http_check",
        {"http_check": http_check_handler(connect, check)},
        connect,
        QueueSettings(),
        host="tools-1",
        idle_s=0.05,
    )
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if all(row[3] == "done" for row in http_jobs(db)):
            break
        time.sleep(0.05)
    worker.stop.set()
    thread.join(10)
    return asked


def test_the_worker_tests_the_link_and_stores_the_result(db: Any) -> None:
    fetch(db, Moodle())
    asked = run_worker(db, HttpOkResult("fail", "status_not_2xx", 503, 88))
    assert asked == ["https://example.org/d21"]
    assert [row[3] for row in http_jobs(db)] == ["done"]
    rows = db.execute(
        "SELECT check_key, result, reason_code, evidence, learner_originated, duration_ms "
        "FROM grading.submission_check"
    ).fetchall()
    assert rows == [("1.1", "fail", "status_not_2xx", "HTTP 503 in 88 ms", False, 88)]


def test_a_job_that_runs_twice_keeps_the_first_result(db: Any) -> None:
    fetch(db, Moodle())
    run_worker(db, HttpOkResult("pass", None, 200, 40))
    # The job runs again (for example after a lost lease): the stored row is left as it is.
    db.execute(
        "UPDATE grading.job SET status = 'queued', finished_at = NULL WHERE type = 'http_check'"
    )
    run_worker(db, HttpOkResult("fail", "timeout", None, 10000))
    rows = db.execute(
        "SELECT result, evidence FROM grading.submission_check"
    ).fetchall()
    assert rows == [("pass", "HTTP 200 in 40 ms")]


# --- `python -m grading.worker http_check` (design §6.2) ----------------------------------------


def worker_cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stop = threading.Event()
    stop.set()  # a normal run ends at once
    code = worker_main(
        ["http_check", *args],
        environ={**ENV, "GRADING_DATABASE_URL": URL},
        transport=lambda: FakeMoodle(
            failure=AssertionError("http_check never reaches Moodle")
        ),
        out=out,
        err=err,
        stop=stop,
    )
    return code, out.getvalue(), err.getvalue()


def test_the_worker_command_lists_checks_and_reports_without_moodle(db: Any) -> None:
    fetch(db, Moodle())
    code, out, _ = worker_cli("--dry-run")
    assert code == 0 and "1 http_check job(s) would be claimed" in out
    assert "example.org" not in out  # the link is not printed
    code, out, err = worker_cli("--check")
    assert (code, err) == (0, "") and "1 http_check job(s) are waiting" in out
    assert worker_cli()[0] == 0
    assert [row[3] for row in http_jobs(db)] == ["queued"]  # nothing was claimed

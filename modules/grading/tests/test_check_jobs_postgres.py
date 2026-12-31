"""FR-G-02: a new version's check job and when its draft is queued, on a real database.

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from grading.check_config import CheckConfig, parse_check_config
from grading.check_jobs import queue_waiting_drafts
from grading.fetch import SubmissionPlan
from grading.jobs.fetch_job import _start_checks
from grading.jobs.queue import QueueSettings
from contracts import Check, Criterion, MarkingTable
from test_fetch_job_postgres import URL, FakeMoodle, confirm, database, db, fetch

__all__ = ["database", "db"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture(autouse=True)
def clean(db: Any) -> Any:
    yield
    # The shared fixtures do not know about check runs, which point at the versions.
    for table in ("submission_check", "check_run", "job"):
        db.execute(f"DELETE FROM grading.{table}")  # noqa: S608 - fixed names


CHECKS = (
    Check("repo_clone", None),
    Check("repo_file", "README.md"),
    Check("word_count", "3"),
)


def _start(
    db: Any,
    repo_url: str | None,
    *,
    http: bool = False,
    table_checks: tuple[Check, ...] = CHECKS,
    config: CheckConfig | None = None,
) -> None:
    confirm(db)
    fetch(db, FakeMoodle())  # stores one version
    for table in ("submission_check", "check_run", "job"):
        db.execute(f"DELETE FROM grading.{table}")  # noqa: S608 - fixed names
    version = db.execute("SELECT id FROM grading.submission_version").fetchone()[0]
    checks = table_checks
    if http:
        checks = (*checks, Check("http_ok", "demo_url"))
    criterion = Criterion("Works", 5, "All", checks)
    table = MarkingTable("table", (criterion,), 5)
    plan = SubmissionPlan(
        21,
        0,
        "to_grade",
        {} if repo_url else {"repository": "field_missing"},
        demo_url="https://demo.example.test" if http else None,
        report_text="one two three",
        repo_url=repo_url,
    )
    with db.transaction():
        _start_checks(
            db, QueueSettings(), None, "moodle53", 6, version, table, plan, True, config
        )


def _jobs(db: Any) -> list[str]:
    rows = db.execute("SELECT type FROM grading.job ORDER BY type").fetchall()
    return [row[0] for row in rows]


def _finish(db: Any, kind: str) -> None:
    db.execute(
        "UPDATE grading.job SET status = 'done', finished_at = now() WHERE type = %s",
        (kind,),
    )


def test_the_draft_waits_for_the_check_job_and_is_queued_once(db: Any) -> None:
    _start(db, "https://git.example.test/a/b")
    assert _jobs(db) == ["check"]
    payload = db.execute("SELECT payload FROM grading.job").fetchone()[0]
    assert payload["word_count"] == 3 and payload["limits"] == {}
    assert [c["key"] for c in payload["checks"]] == ["1.1", "1.2", "1.3"]
    assert uuid.UUID(payload["check_run"])
    assert queue_waiting_drafts(db, QueueSettings()) == 0
    _finish(db, "check")
    assert queue_waiting_drafts(db, QueueSettings()) == 1
    assert queue_waiting_drafts(db, QueueSettings()) == 0
    assert _jobs(db) == ["check", "draft"]


def test_the_draft_also_waits_for_the_http_check(db: Any) -> None:
    _start(db, "https://git.example.test/a/b", http=True)
    assert _jobs(db) == ["check", "http_check"]
    _finish(db, "check")
    assert queue_waiting_drafts(db, QueueSettings()) == 0
    _finish(db, "http_check")
    assert queue_waiting_drafts(db, QueueSettings()) == 1


def test_without_a_repository_nothing_passes_except_the_word_count(db: Any) -> None:
    _start(db, None)
    assert _jobs(db) == ["draft"]
    rows = db.execute(
        "SELECT check_name, result, reason_code FROM grading.submission_check "
        "ORDER BY check_key"
    ).fetchall()
    assert rows == [
        ("repo_clone", "fail", "field_missing"),
        ("repo_file", "fail", "field_missing"),
        ("word_count", "pass", None),
    ]


def _age(db: Any, seconds: int) -> None:
    db.execute(
        "UPDATE grading.job SET created_at = now() - make_interval(secs => %s) "
        "WHERE type = 'check'",
        (seconds,),
    )


def test_a_check_no_sandbox_takes_does_not_block_the_draft(db: Any) -> None:
    _start(db, "https://git.example.test/a/b")
    _age(db, 30)
    assert queue_waiting_drafts(db, QueueSettings(), wait_s=60) == 0
    _age(db, 61)
    assert queue_waiting_drafts(db, QueueSettings(), wait_s=60) == 1
    assert queue_waiting_drafts(db, QueueSettings(), wait_s=60) == 0
    job = db.execute(
        "SELECT status, error_code FROM grading.job WHERE type = 'check'"
    ).fetchone()
    assert job == ("failed", "sandbox_unavailable")
    rows = db.execute(
        "SELECT DISTINCT result, reason_code FROM grading.submission_check"
    ).fetchall()
    assert rows == [("error", "sandbox_unavailable")]


@pytest.mark.parametrize(
    "sign_of_life",
    [
        "status = 'running', lease_owner = 'sandbox', lease_expires_at = now() + interval '1 minute'",
        "status = 'done', finished_at = now()",
    ],
)
def test_a_busy_sandbox_is_not_called_unavailable(db: Any, sign_of_life: str) -> None:
    _start(db, "https://git.example.test/a/b")
    _age(db, 61)
    db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, "
        "max_attempts, idempotency_key, payload) "
        "SELECT run_id, type, site_id, moodle_course_id, version_id, max_attempts, "
        "'check:other', jsonb_build_object('check_run', gen_random_uuid()) FROM grading.job"
    )
    db.execute(
        f"UPDATE grading.job SET {sign_of_life} WHERE idempotency_key = 'check:other'"  # noqa: S608
    )
    db.execute(
        "UPDATE grading.job SET created_at = now() WHERE idempotency_key = 'check:other'"
    )
    queue_waiting_drafts(db, QueueSettings(), wait_s=60)
    status = db.execute(
        "SELECT status FROM grading.job WHERE idempotency_key LIKE 'check:%' "
        "AND idempotency_key <> 'check:other'"
    ).fetchone()[0]
    assert status == "queued"


COMMANDS = """schema: learnops.checks/v1
image: python312
commands:
  setup:
    argv: ["python", "-m", "compileall", "-q", "."]
    timeout_s: 60
    requires: ["bin:python"]
limits: {memory_mb: 1024}
"""


def test_a_command_check_travels_with_what_the_worker_reads(db: Any) -> None:
    checks = (Check("command", "setup"), Check("command", "other"))
    _start(
        db,
        "https://git.example.test/a/b",
        table_checks=checks,
        config=parse_check_config(COMMANDS),
    )
    payload = db.execute("SELECT payload FROM grading.job").fetchone()[0]
    assert payload["limits"] == {"memory_mb": 1024}
    assert payload["checks"] == [
        {
            "key": "1.1",
            "name": "command",
            "arg": "setup",
            "argv": ["python", "-m", "compileall", "-q", "."],
            "timeout_s": 60,
            "requires": ["bin:python"],
        }
    ]
    rows = db.execute(
        "SELECT check_key, result, reason_code FROM grading.submission_check"
    ).fetchall()
    assert rows == [("1.2", "error", "command_not_configured")]


def test_commands_without_a_course_config_queue_the_draft_at_once(db: Any) -> None:
    _start(
        db, "https://git.example.test/a/b", table_checks=(Check("command", "setup"),)
    )
    assert _jobs(db) == ["draft"]
    row = db.execute(
        "SELECT result, reason_code FROM grading.submission_check"
    ).fetchone()
    assert row == ("error", "course_checks_missing")

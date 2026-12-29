"""FR-G-02: a new version's check job and when its draft is queued, on a real database.

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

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
    Check("command", "setup"),
    Check("word_count", "3"),
)


def _start(db: Any, repo_url: str | None, *, http: bool = False) -> None:
    confirm(db)
    fetch(db, FakeMoodle())  # stores one version
    for table in ("submission_check", "check_run", "job"):
        db.execute(f"DELETE FROM grading.{table}")  # noqa: S608 - fixed names
    version = db.execute("SELECT id FROM grading.submission_version").fetchone()[0]
    checks = (*CHECKS, Check("http_ok", "demo_url")) if http else CHECKS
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
            db, QueueSettings(), None, "moodle53", 6, version, table, plan, True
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
    assert payload["report_words"] == 3 and payload["commands"] == {}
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
        ("command", "fail", "field_missing"),
        ("word_count", "pass", None),
    ]

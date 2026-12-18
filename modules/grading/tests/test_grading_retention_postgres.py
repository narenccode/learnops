"""The retention command on PostgreSQL 16 (PRD C3.5 "What is kept", Q34; design §9.4; E6, SEC-07,
OPS-06).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Test data only.
"""

from __future__ import annotations

import io
import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from grading import retention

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
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    for table in (
        "grading.submission_check",
        "grading.check_run",
        "grading.submission_excerpt",
        "grading.draft_set",
        "grading.submission_version",
        "grading.marking_table_snapshot",
        "shared.audit_log",
    ):
        database.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    return database


def version(db: Any) -> uuid.UUID:
    table = db.execute(
        "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, assignment_idnumber, "
        "table_hash, parsed) VALUES ('moodle53', 6, 'week-2', %s, '{}'::jsonb) RETURNING id",
        (uuid.uuid4().hex * 2,),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id) VALUES "
        "('moodle53', 6, 'week-2', 21, %s, %s::jsonb, %s) RETURNING id",
        (f"0:{uuid.uuid4().int % 10**9}", json.dumps({"attempt_number": 0}), table),
    ).fetchone()[0]


def excerpt(
    db: Any, days_ago: int, expires_in: int, text: str = "a private reflection"
) -> None:
    """An excerpt stored `days_ago` days ago that expires `expires_in` days from now."""
    db.execute(
        "INSERT INTO grading.submission_excerpt (version_id, source, text, created_at, expires_at) "
        "VALUES (%s, 'report', %s, now() - make_interval(days => %s), "
        "now() + make_interval(days => %s))",
        (version(db), text, days_ago, expires_in),
    )


def check(db: Any, days_ago: int) -> None:
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id",
        (version(db),),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, "
        "result, evidence, learner_originated, duration_ms, created_at) VALUES (%s, '1.1', "
        "'http_ok', 'demo_url', 'pass', 'HTTP 200 private-page', false, 5, "
        "now() - make_interval(days => %s))",
        (run, days_ago),
    )


def count(db: Any, table: str) -> int:
    return int(db.execute(f"SELECT count(*) FROM grading.{table}").fetchone()[0])  # noqa: S608


def audit(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT actor, action, object_ids->>'table', (object_ids->>'count')::int, object_ids "
        "FROM shared.audit_log ORDER BY id"
    ).fetchall()


def run(db: Any, *argv: str, days: int | None = None) -> tuple[int, str, str]:
    env = {"GRADING_DATABASE_URL": URL}
    if days is not None:
        env["GRADING_RETENTION_DAYS"] = str(days)
    out, err = io.StringIO(), io.StringIO()
    code = retention.main(
        list(argv),
        environ=env,
        connect=lambda url: psycopg.connect(url, autocommit=True),  # type: ignore[union-attr]
        out=out,
        err=err,
    )
    return code, out.getvalue(), err.getvalue()


# --- what is deleted, and what is kept --------------------------------------------------------


def test_expired_excerpts_and_old_check_results_are_deleted_and_the_rest_kept(
    db: Any,
) -> None:
    excerpt(db, days_ago=31, expires_in=-1)  # expired yesterday
    excerpt(db, days_ago=1, expires_in=29)  # fresh
    check(db, days_ago=31)
    check(db, days_ago=29)
    code, out, err = run(db)
    assert (code, err) == (0, "")
    assert "Deleted 1 report excerpt(s) and 1 check result(s) (kept 30 day(s)" in out
    assert (count(db, "submission_excerpt"), count(db, "submission_check")) == (1, 1)
    # The versions and their check runs (ids only) stay: they are under the project retention.
    assert (count(db, "submission_version"), count(db, "check_run")) == (4, 2)


def test_each_deletion_is_audited_with_the_table_count_and_cutoff_only(db: Any) -> None:
    excerpt(db, days_ago=31, expires_in=-1)
    check(db, days_ago=40)
    run(db)
    rows = audit(db)
    assert sorted(row[:4] for row in rows) == [
        (
            "system:grading-retention",
            "retention.deleted",
            "grading.submission_check",
            1,
        ),
        (
            "system:grading-retention",
            "retention.deleted",
            "grading.submission_excerpt",
            1,
        ),
    ]
    assert all(set(row[4]) == {"table", "count", "cutoff"} for row in rows)
    assert "private" not in repr(rows)  # never the text


def test_an_excerpt_goes_by_its_own_expiry_not_by_the_current_setting(db: Any) -> None:
    excerpt(
        db, days_ago=40, expires_in=5, text="stored long ago, kept longer"
    )  # not yet due
    excerpt(
        db, days_ago=2, expires_in=-1, text="stored lately, short expiry"
    )  # due now
    run(db, days=30)
    assert db.execute("SELECT text FROM grading.submission_excerpt").fetchall() == [
        ("stored long ago, kept longer",)
    ]


def test_the_setting_moves_the_cutoff_for_check_results(db: Any) -> None:
    check(db, days_ago=8)
    check(db, days_ago=6)
    run(db, days=7)
    assert count(db, "submission_check") == 1


def test_a_large_backlog_is_deleted_in_batches_each_audited(db: Any) -> None:
    for _ in range(5):
        check(db, days_ago=60)
    at = retention.cutoff(db, 30)
    assert retention.delete_due(db, at, batch=2) == {
        "submission_excerpt": 0,
        "submission_check": 5,
    }
    assert [row[3] for row in audit(db)] == [2, 2, 1]
    assert count(db, "submission_check") == 0


def test_nothing_due_deletes_nothing_and_audits_nothing(db: Any) -> None:
    excerpt(db, days_ago=1, expires_in=29)
    code, out, _ = run(db)
    assert code == 0 and "Deleted 0 report excerpt(s) and 0 check result(s)" in out
    assert audit(db) == [] and count(db, "submission_excerpt") == 1


# --- looking before deleting --------------------------------------------------------------------


def test_dry_run_counts_what_is_due_and_deletes_nothing(db: Any) -> None:
    excerpt(db, days_ago=31, expires_in=-1)
    check(db, days_ago=31)
    check(db, days_ago=45)
    code, out, err = run(db, "--dry-run")
    assert (code, err) == (0, "")
    assert "Dry run: 1 report excerpt(s) and 2 check result(s) are due" in out
    assert "Nothing was deleted" in out
    assert (
        count(db, "submission_excerpt"),
        count(db, "submission_check"),
        audit(db),
    ) == (1, 2, [])


def test_check_tests_the_settings_and_database_and_deletes_nothing(db: Any) -> None:
    excerpt(db, days_ago=31, expires_in=-1)
    code, out, _ = run(db, "--check", days=10)
    assert code == 0 and out.startswith("OK:") and "10 day(s)" in out
    assert count(db, "submission_excerpt") == 1 and audit(db) == []


def test_output_never_holds_the_text_or_the_address(db: Any) -> None:
    excerpt(db, days_ago=31, expires_in=-1)
    for argv in ([], ["--dry-run"], ["--check"]):
        _, out, err = run(db, *argv)
        assert "private" not in out + err and URL not in out + err

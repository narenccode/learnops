"""The retention command on PostgreSQL 16 (PRD C3.5 "What is kept", Q34 and Q72; design §9.4; E6,
SEC-07, OPS-06).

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
        "grading.job",
        "grading.submission_excerpt",
        "grading.draft_set",
        "grading.similarity_flag",
        "grading.similarity_fingerprint",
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


def fingerprint(db: Any, days_ago: int) -> None:
    db.execute(
        "INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, "
        "fingerprint, status, created_at) VALUES (%s, 'report', 'winnow1-k7-w4', "
        "'{\"hashes\": [[1, \"report\", 1]]}'::jsonb, 'ok', now() - make_interval(days => %s))",
        (version(db), days_ago),
    )


DEMO = "https://learner-21.example.test/private-demo"
MENTOR = "mentor-sub-7"  # a pseudonymous LTI sub, test data


def job(
    db: Any, status: str, ended_days_ago: int | None = None, created_days_ago: int = 40
) -> uuid.UUID:
    """An http_check job holding a learner's demo link; ended `ended_days_ago` days ago if ended."""
    running = status == "running"
    return db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "status, attempts, max_attempts, idempotency_key, lease_owner, lease_expires_at, "
        "created_at, finished_at, requested_by) VALUES (%s, 'http_check', 'moodle53', 6, %s, "
        "%s::jsonb, %s, 1, 3, %s, %s, CASE WHEN %s THEN now() + interval '1 minute' END, "
        "now() - make_interval(days => %s), "
        "CASE WHEN %s::int IS NULL THEN NULL ELSE now() - make_interval(days => %s::int) END, %s) "
        "RETURNING id",
        (
            uuid.uuid4(),
            version(db),
            json.dumps({"demo_url": DEMO, "check_key": "1.1"}),
            status,
            f"http_check:{uuid.uuid4()}",
            "w" if running else None,
            running,
            created_days_ago,
            ended_days_ago,
            ended_days_ago,
            MENTOR,
        ),
    ).fetchone()[0]


def payload(db: Any, job_id: uuid.UUID) -> dict[str, Any]:
    return dict(
        db.execute(
            "SELECT payload FROM grading.job WHERE id = %s", (job_id,)
        ).fetchone()[0]
    )


def requested_by(db: Any, job_id: uuid.UUID) -> str | None:
    row = db.execute(
        "SELECT requested_by FROM grading.job WHERE id = %s", (job_id,)
    ).fetchone()
    return None if row[0] is None else str(row[0])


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
    assert (
        "Deleted 1 report excerpt(s), 1 check result(s), 0 similarity fingerprint(s) and 0 similarity "
        "flag(s), and emptied" in out
    )
    assert (count(db, "submission_excerpt"), count(db, "submission_check")) == (1, 1)
    # The versions and their check runs (ids only) stay: they are under the project retention.
    assert (count(db, "submission_version"), count(db, "check_run")) == (4, 2)


def test_old_similarity_fingerprints_are_deleted_and_fresh_ones_kept(db: Any) -> None:
    fingerprint(db, days_ago=31)
    fingerprint(db, days_ago=29)
    code, out, _ = run(db, "--dry-run")
    assert (
        code == 0
        and "1 similarity fingerprint(s) and 0 similarity flag(s) are due" in out
    )
    code, out, _ = run(db)
    assert (
        code == 0 and "1 similarity fingerprint(s) and 0 similarity flag(s), and" in out
    )
    assert count(db, "similarity_fingerprint") == 1
    assert [row[1:4] for row in audit(db)] == [
        ("retention.deleted", "grading.similarity_fingerprint", 1)
    ]
    # The versions stay: they are under the project retention.
    assert count(db, "submission_version") == 2


def flag(db: Any, days_ago: int) -> None:
    first, second = sorted([version(db), version(db)])
    db.execute(
        "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, kind, "
        "method_version, created_at) VALUES (%s, %s, 0.9, 0.4, 'report', 'winnow1-k7-w4', "
        "now() - make_interval(days => %s))",
        (first, second, days_ago),
    )


def test_old_similarity_flags_are_deleted_and_fresh_ones_kept(db: Any) -> None:
    flag(db, days_ago=31)
    flag(db, days_ago=29)
    code, out, _ = run(db, "--dry-run")
    assert (
        code == 0
        and "0 similarity fingerprint(s) and 1 similarity flag(s) are due" in out
    )
    code, out, _ = run(db)
    assert code == 0 and "1 similarity flag(s), and emptied" in out
    assert count(db, "similarity_flag") == 1
    assert [row[1:4] for row in audit(db)] == [
        ("retention.deleted", "grading.similarity_flag", 1)
    ]
    assert count(db, "submission_version") == 4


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
        "similarity_fingerprint": 0,
        "similarity_flag": 0,
        "job": 0,
    }
    assert [row[3] for row in audit(db)] == [2, 2, 1]
    assert count(db, "submission_check") == 0


def test_nothing_due_deletes_nothing_and_audits_nothing(db: Any) -> None:
    excerpt(db, days_ago=1, expires_in=29)
    code, out, _ = run(db)
    assert code == 0 and "Deleted 0 report excerpt(s), 0 check result(s)" in out
    assert audit(db) == [] and count(db, "submission_excerpt") == 1


# --- looking before deleting --------------------------------------------------------------------


def test_dry_run_counts_what_is_due_and_deletes_nothing(db: Any) -> None:
    excerpt(db, days_ago=31, expires_in=-1)
    check(db, days_ago=31)
    check(db, days_ago=45)
    code, out, err = run(db, "--dry-run")
    assert (code, err) == (0, "")
    assert (
        "Dry run: 1 report excerpt(s), 2 check result(s), 0 similarity fingerprint(s) and 0 "
        "similarity flag(s) are due" in out
    )
    assert "Nothing was changed" in out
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
    job(db, "done", ended_days_ago=40)
    for argv in ([], ["--dry-run"], ["--check"]):
        _, out, err = run(db, *argv)
        assert "private" not in out + err and URL not in out + err
        assert "learner-21" not in out + err  # never a payload value


# --- job payloads (Q72) -------------------------------------------------------------------------


def test_the_payload_of_jobs_that_ended_before_the_cutoff_is_emptied_and_the_rows_stay(
    db: Any,
) -> None:
    old = [
        job(db, status, ended_days_ago=31) for status in ("done", "failed", "cancelled")
    ]
    recent = job(db, "done", ended_days_ago=29)
    code, out, err = run(db)
    assert (code, err) == (0, "")
    assert "emptied the payload of 3 ended job(s)" in out
    assert [payload(db, j) for j in old] == [{}, {}, {}]
    assert payload(db, recent)["demo_url"] == DEMO
    # The mentor's pseudonymous id goes with the payload (Q72: non-identifying audit info only).
    assert [requested_by(db, j) for j in old] == [None, None, None]
    assert requested_by(db, recent) == MENTOR
    # The rows and their audit columns stay.
    assert count(db, "job") == 4
    assert (
        db.execute(
            "SELECT count(*) FROM grading.job WHERE status IN ('done', 'failed', 'cancelled') "
            "AND finished_at IS NOT NULL AND attempts = 1"
        ).fetchone()[0]
        == 4
    )


def test_a_queued_or_running_job_keeps_its_payload_however_old(db: Any) -> None:
    queued = job(db, "queued", created_days_ago=90)
    running = job(db, "running", created_days_ago=90)
    run(db)
    assert payload(db, queued)["demo_url"] == DEMO
    assert payload(db, running)["demo_url"] == DEMO
    assert audit(db) == []


def test_a_check_run_that_refers_to_a_cleared_job_stays_valid(db: Any) -> None:
    ended = job(db, "done", ended_days_ago=31)
    db.execute(
        "INSERT INTO grading.check_run (version_id, job_id) SELECT version_id, id FROM grading.job "
        "WHERE id = %s",
        (ended,),
    )
    run(db)
    assert payload(db, ended) == {}
    assert (
        db.execute(
            "SELECT count(*) FROM grading.check_run c JOIN grading.job j ON j.id = c.job_id"
        ).fetchone()[0]
        == 1
    )


def test_clearing_is_audited_with_the_table_count_and_cutoff_only(db: Any) -> None:
    job(db, "done", ended_days_ago=31)
    job(db, "failed", ended_days_ago=45)
    run(db)
    rows = audit(db)
    assert [row[:4] for row in rows] == [
        ("system:grading-retention", "retention.payload_cleared", "grading.job", 2)
    ]
    assert set(rows[0][4]) == {"table", "count", "cutoff"}
    assert "learner-21" not in repr(rows)


def test_a_second_run_clears_nothing_and_audits_nothing(db: Any) -> None:
    job(db, "done", ended_days_ago=31)
    run(db)
    code, out, _ = run(db)
    assert code == 0 and "emptied the payload of 0 ended job(s)" in out
    assert len(audit(db)) == 1


def test_a_job_whose_payload_is_already_empty_still_loses_its_requester(
    db: Any,
) -> None:
    j = job(db, "done", ended_days_ago=31)
    db.execute("UPDATE grading.job SET payload = '{}'::jsonb WHERE id = %s", (j,))
    code, out, _ = run(db)
    assert code == 0 and "emptied the payload of 1 ended job(s)" in out
    assert requested_by(db, j) is None


def test_the_setting_moves_the_cutoff_for_job_payloads(db: Any) -> None:
    older = job(db, "done", ended_days_ago=8)
    newer = job(db, "done", ended_days_ago=6)
    run(db, days=7)
    assert (payload(db, older), "demo_url" in payload(db, newer)) == ({}, True)


def test_a_job_row_another_transaction_holds_is_left_for_the_next_run(db: Any) -> None:
    held = job(db, "done", ended_days_ago=31)
    free = job(db, "done", ended_days_ago=31)
    assert psycopg is not None
    with psycopg.connect(URL) as other:
        other.execute("SELECT id FROM grading.job WHERE id = %s FOR UPDATE", (held,))
        assert retention.clear_job_payloads(db, retention.cutoff(db, 30)) == 1
        other.rollback()
    assert (payload(db, free), payload(db, held)["demo_url"]) == ({}, DEMO)


def test_dry_run_counts_ended_jobs_with_a_payload_and_changes_nothing(db: Any) -> None:
    ended = job(db, "done", ended_days_ago=31)
    job(db, "queued", created_days_ago=90)
    code, out, _ = run(db, "--dry-run")
    assert code == 0 and "and 1 ended job(s) still hold a payload" in out
    assert payload(db, ended)["demo_url"] == DEMO and audit(db) == []

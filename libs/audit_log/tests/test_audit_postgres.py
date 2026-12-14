"""OPS-06 on a real PostgreSQL 16: the row lands with the right columns, an update is refused, and an
entry written inside the caller's transaction disappears when that transaction is rolled back.

Runs only when TEST_DATABASE_URL is set. It creates and drops the shared tables, so it **refuses to run
unless that database is empty**. Without the variable every test here is skipped, and a skipped test
shows nothing about the SQL.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from audit_log import AuditEntry, AuditError, record
from db_migrate.discovery import discover
from db_migrate.postgres import open_store
from db_migrate.runner import Migration, down, up

REPO = Path(__file__).resolve().parents[3]
URL = os.environ.get("TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not URL, reason="TEST_DATABASE_URL is not set: SQL not tested"
)

# Any schema of our own, or anything at all in `public`.
NOT_EMPTY = """
SELECT n.nspname FROM pg_namespace n
WHERE n.nspname !~ '^pg_' AND n.nspname NOT IN ('information_schema', 'public')
UNION
SELECT n.nspname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
"""
SELECT_ALL = (
    "SELECT module, actor, action, iss, lti_context_id, object_ids, occurred_at "
    "FROM shared.audit_log ORDER BY id"
)


def shared_only() -> list[Migration]:
    return [m for m in discover(REPO) if m.area == "shared"]


def require_empty(connection: Any) -> None:
    found = sorted(row[0] for row in connection.execute(NOT_EMPTY).fetchall())
    if found:
        pytest.fail(
            f"TEST_DATABASE_URL is not an empty database (found schemas: {', '.join(found)}). "
            "Nothing was changed. Point it at a new, empty throwaway database."
        )


@pytest.fixture
def database() -> Iterator[Any]:
    """A connection to an empty database with the shared tables, left empty again."""
    import psycopg

    with psycopg.connect(URL, autocommit=True) as connection:
        require_empty(
            connection
        )  # before the `try`: a refused database is never cleaned up
        try:
            with open_store(URL, write=True) as store:
                up(store, shared_only())
            yield connection
        finally:
            with open_store(URL, write=True) as store:
                while down(store, shared_only(), "shared") is not None:
                    pass
            connection.execute("DROP TABLE IF EXISTS shared.schema_migration")
            connection.execute("DROP SCHEMA IF EXISTS shared")


def test_a_person_entry_lands_with_every_column(database: Any) -> None:
    record(
        database,
        AuditEntry(
            module="video",
            actor="sub-of-a-mentor",
            action="lesson.approve",
            iss="https://moodle.lab.invalid",
            lti_context_id="42",
            object_ids={"lesson_id": 7, "slug": "intro-01"},
        ),
    )
    (row,) = database.execute(SELECT_ALL).fetchall()
    assert row[:6] == (
        "video",
        "sub-of-a-mentor",
        "lesson.approve",
        "https://moodle.lab.invalid",
        "42",
        {"lesson_id": 7, "slug": "intro-01"},
    )
    assert row[6] is not None  # the database's own clock


def test_a_system_entry_needs_no_issuer(database: Any) -> None:
    record(
        database, AuditEntry(module="video", actor="system:worker-1", action="job.run")
    )
    (row,) = database.execute(SELECT_ALL).fetchall()
    assert row[3] is None and row[4] is None and row[5] == {}


def test_entries_are_kept_in_the_order_they_were_written(database: Any) -> None:
    for number in (1, 2, 3):
        record(
            database,
            AuditEntry(
                module="video",
                actor="system:worker-1",
                action="job.run",
                object_ids={"job_id": number},
            ),
        )
    rows = database.execute(SELECT_ALL).fetchall()
    assert [row[5]["job_id"] for row in rows] == [1, 2, 3]


def test_a_written_entry_cannot_be_changed(database: Any) -> None:
    import psycopg

    record(database, AuditEntry(module="video", actor="system:t", action="job.run"))
    with pytest.raises(psycopg.errors.RaiseException):
        database.execute("UPDATE shared.audit_log SET action = 'x'")


def test_the_entry_joins_the_callers_transaction(database: Any) -> None:
    entry = AuditEntry(module="video", actor="system:t", action="lesson.remove")
    with pytest.raises(RuntimeError):
        with database.transaction():
            record(database, entry)
            raise RuntimeError("the state change failed")
    assert database.execute(SELECT_ALL).fetchall() == []
    with database.transaction():
        record(database, entry)
    assert len(database.execute(SELECT_ALL).fetchall()) == 1


def test_a_database_failure_is_an_audit_error(database: Any) -> None:
    import psycopg

    closed = psycopg.connect(URL, autocommit=True)
    closed.close()
    with pytest.raises(AuditError) as error:
        record(closed, AuditEntry(module="video", actor="system:t", action="job.run"))
    assert "OperationalError" in str(error.value)
    assert database.execute(SELECT_ALL).fetchall() == []

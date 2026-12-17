"""up, down and up again on a real PostgreSQL 16 (PRD OPS-07).

Runs only when TEST_DATABASE_URL is set. It creates and drops the shared tables, so it **refuses to
run unless that database is empty**. Without the variable every test here is skipped, and a skipped test shows
nothing about the SQL.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from db_migrate.discovery import discover
from db_migrate.postgres import open_store
from db_migrate.runner import Migration, down, pending, up

REPO = Path(__file__).resolve().parents[3]
URL = os.environ.get("TEST_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not URL, reason="TEST_DATABASE_URL is not set: SQL not tested"
)

INSERT_LINK = (
    "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id) "
    "VALUES (%s, %s, %s, %s)"
)


# Any schema of our own, or anything at all in `public`.
NOT_EMPTY = """
SELECT n.nspname FROM pg_namespace n
WHERE n.nspname !~ '^pg_' AND n.nspname NOT IN ('information_schema', 'public')
UNION
SELECT n.nspname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
"""


def require_empty(connection: Any) -> None:
    found = sorted(row[0] for row in connection.execute(NOT_EMPTY).fetchall())
    if found:
        pytest.fail(
            f"TEST_DATABASE_URL is not an empty database (found schemas: {', '.join(found)}). "
            "Nothing was changed. Point it at a new, empty throwaway database."
        )


def shared_only() -> list[Migration]:
    return [m for m in discover(REPO) if m.area == "shared"]


def revert_all(migrations: list[Migration]) -> None:
    with open_store(URL, write=True) as store:
        while down(store, migrations, "shared") is not None:
            pass


@pytest.fixture
def empty() -> Iterator[Any]:
    """A connection to a database checked to be empty, and left empty again."""
    import psycopg

    with psycopg.connect(URL, autocommit=True) as connection:
        require_empty(
            connection
        )  # before the `try`: a refused database is never cleaned up
        try:
            yield connection
        finally:
            revert_all(shared_only())
            connection.execute("DROP TABLE IF EXISTS shared.schema_migration")
            connection.execute("DROP SCHEMA IF EXISTS shared")


@pytest.fixture
def database(empty: Any) -> Any:
    with open_store(URL, write=True) as store:
        up(store, shared_only())
    return empty


def test_up_down_up(empty: Any) -> None:
    migrations = shared_only()
    with open_store(URL, write=True) as store:
        assert up(store, migrations) == migrations
    revert_all(migrations)
    with open_store(URL, write=True) as store:
        assert pending(store, migrations) == migrations
        assert up(store, migrations) == migrations


@pytest.mark.parametrize(
    "row",
    [
        ("https://a.invalid", "7", "other", 7),  # same issuer and context
        ("https://b.invalid", "7", "moodle53", 7),  # same site and course
        ("https://c.invalid", "8", "moodle53", 9),  # context differs from the course id
        ("https://c.invalid", "0", "moodle53", 0),  # course id not positive
    ],
)
def test_course_link_refuses_what_decision_0015_forbids(
    database: Any, row: tuple[str, str, str, int]
) -> None:
    import psycopg

    database.execute(INSERT_LINK, ("https://a.invalid", "7", "moodle53", 7))
    with pytest.raises(psycopg.errors.IntegrityError):
        database.execute(INSERT_LINK, row)


def test_audit_log_rows_cannot_be_changed(database: Any) -> None:
    import psycopg

    database.execute(
        "INSERT INTO shared.audit_log (module, actor, action) VALUES ('checker', 'system:t', 'x')"
    )
    with pytest.raises(psycopg.errors.RaiseException):
        database.execute("UPDATE shared.audit_log SET action = 'y'")
    database.execute("DELETE FROM shared.audit_log")  # retention deletes rows


INSERT_AUDIT = (
    "INSERT INTO shared.audit_log (module, actor, action, iss, lti_context_id) "
    "VALUES ('checker', %s, 'x', %s, %s)"
)


@pytest.mark.parametrize(
    "actor,iss,context",
    [
        ("42", None, None),
        ("system:worker", None, "7"),
        ("42", "", None),
    ],
    ids=["sub without issuer", "course without issuer", "empty issuer"],
)
def test_audit_log_needs_the_issuer(
    database: Any, actor: str, iss: str | None, context: str | None
) -> None:
    import psycopg

    with pytest.raises(psycopg.errors.CheckViolation):
        database.execute(INSERT_AUDIT, (actor, iss, context))


def test_audit_log_allows_an_action_with_no_course(database: Any) -> None:
    database.execute(INSERT_AUDIT, ("42", "https://a.invalid", None))
    database.execute(INSERT_AUDIT, ("system:worker", None, None))

"""up, down and up again on a real PostgreSQL 16 (PRD OPS-07).

Runs only when TEST_DATABASE_URL names an **empty, throwaway** database: it creates and drops the
shared tables there. Without the variable every test here is skipped, and a skipped test shows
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


def shared_only() -> list[Migration]:
    return [m for m in discover(REPO) if m.area == "shared"]


def revert_all(migrations: list[Migration]) -> None:
    with open_store(URL, write=True) as store:
        while down(store, migrations, "shared") is not None:
            pass


@pytest.fixture
def database() -> Iterator[Any]:
    import psycopg

    migrations = shared_only()
    with open_store(URL, write=True) as store:
        up(store, migrations)
    try:
        with psycopg.connect(URL, autocommit=True) as connection:
            yield connection
    finally:
        revert_all(migrations)


def test_up_down_up() -> None:
    migrations = shared_only()
    with open_store(URL, write=True) as store:
        assert up(store, migrations) == migrations
    revert_all(migrations)
    with open_store(URL, write=True) as store:
        assert pending(store, migrations) == migrations
        assert up(store, migrations) == migrations
    revert_all(migrations)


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

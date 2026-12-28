"""PostgresCourseLinkStore on PostgreSQL 16 (decision 0015). Test data only.

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared migrations are applied with the shared runner's discovery and reverted at the end.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from lti.gateway.course_link import CourseLink, PostgresCourseLinkStore

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[4]
ISS = "https://moodle53.test"

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    from db_migrate.discovery import discover

    assert psycopg is not None
    shared = [m for m in discover(ROOT) if m.area == "shared"]
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")
        for migration in shared:
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        for migration in reversed(shared):
            conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def store(database: Any) -> Iterator[PostgresCourseLinkStore]:
    database.execute("DELETE FROM shared.course_link")
    yield PostgresCourseLinkStore(URL)


def link(
    iss: str = ISS, course_id: int = 38, shortname: str | None = "T1"
) -> CourseLink:
    return CourseLink(iss, "moodle53", course_id, shortname)


def test_a_new_link_is_inserted_and_found(store: PostgresCourseLinkStore) -> None:
    assert not store.exists(ISS, "38")
    assert store.insert(link()) == "inserted"
    assert store.exists(ISS, "38")


def test_the_same_link_again_changes_nothing(
    store: PostgresCourseLinkStore, database: Any
) -> None:
    store.insert(link(shortname="OLD"))
    before = database.execute(
        "SELECT id, created_at, course_shortname FROM shared.course_link"
    ).fetchall()
    assert store.insert(link(shortname="NEW")) == "exists"
    after = database.execute(
        "SELECT id, created_at, course_shortname FROM shared.course_link"
    ).fetchall()
    assert before == after and after[0][2] == "OLD"


def test_another_issuer_for_the_same_site_and_course_is_a_conflict(
    store: PostgresCourseLinkStore, database: Any
) -> None:
    store.insert(link())
    assert store.insert(link(iss="https://other.test")) == "conflict"
    (count,) = database.execute("SELECT count(*) FROM shared.course_link").fetchone()
    assert count == 1


def test_a_missing_short_name_is_stored_as_null(
    store: PostgresCourseLinkStore, database: Any
) -> None:
    store.insert(link(shortname=None))
    (name,) = database.execute(
        "SELECT course_shortname FROM shared.course_link"
    ).fetchone()
    assert name is None

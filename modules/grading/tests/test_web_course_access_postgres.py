"""Course access's read of `shared.course_link` on PostgreSQL 16 (PRD SEC-02; design §6.1, §5.1).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared migrations are applied with the shared runner's discovery and reverted at the end. Test
data only: fictional issuers and courses.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from grading.web.course_access import CourseLink, LinksDown, PostgresCourseLinks

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
ISS = "https://moodle53.lab.invalid"
OTHER_ISS = "https://moodle45.lab.invalid"

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    from db_migrate.discovery import discover

    migrations = [m for m in discover(ROOT) if m.area == "shared"]
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")  # the runner makes it, not a migration
        for migration in migrations:
            conn.execute(migration.up_sql)
        conn.execute(
            "INSERT INTO shared.course_link "
            "(iss, lti_context_id, site_id, moodle_course_id, course_shortname) VALUES "
            "(%s, '6', 'moodle53', 6, 'DEMO'), (%s, '6', 'moodle45', 6, NULL)",
            (ISS, OTHER_ISS),
        )
        yield conn
        for migration in reversed(migrations):
            conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")  # fails if a down step left anything behind


def test_a_linked_course_is_found_by_issuer_and_context_id(database: Any) -> None:
    links = PostgresCourseLinks(URL, 5.0)
    assert links.find(ISS, "6") == CourseLink("moodle53", 6, "DEMO")
    # The same course number on the other site is that site's own link, never this one.
    assert links.find(OTHER_ISS, "6") == CourseLink("moodle45", 6, None)


def test_an_unlinked_course_or_issuer_is_not_found(database: Any) -> None:
    links = PostgresCourseLinks(URL, 5.0)
    assert links.find(ISS, "7") is None
    assert links.find("https://unknown.lab.invalid", "6") is None
    # The issuer exactly as launched, no case folding (B3 7.1).
    assert links.find(ISS.upper(), "6") is None


def test_the_lookup_cannot_write(database: Any) -> None:
    from grading.web import course_access

    # The connection is read-only, so even a write sent through it is refused.
    original = course_access.FIND_LINK
    course_access.FIND_LINK = (
        "DELETE FROM shared.course_link WHERE iss = %s AND lti_context_id = %s"
    )
    try:
        with pytest.raises(LinksDown):
            PostgresCourseLinks(URL, 5.0).find(ISS, "6")
    finally:
        course_access.FIND_LINK = original
    assert (
        database.execute("SELECT count(*) FROM shared.course_link").fetchone()[0] == 2
    )


def test_a_database_that_does_not_answer_is_links_down() -> None:
    with pytest.raises(LinksDown):
        PostgresCourseLinks("postgresql://nobody:test-only@127.0.0.1:9/none", 1.0).find(
            ISS, "6"
        )

"""POST /api/courses/{course}/fetch on PostgreSQL 16 (FR-G-01; design §6.1, §6.4; PRD OPS-06).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. The session is a fake; the course link, the queue and the audit log are real. Test data only.
"""

from __future__ import annotations

import io
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_fetch_cli import BASE as CLI_ARGS
from test_fetch_cli import ENV, FakeMoodle
from test_web_course_access import (
    BASE,
    COOKIE,
    ISS,
    LINK,
    MENTOR,
    Sessions,
    change_headers,
)

from gateway_session import SESSION_COOKIE, Principal
from grading.cli import main as grading_main
from grading.jobs.fetch_job import fetch_key
from grading.jobs.queue import QueueSettings
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.fetch_route import FetchesDown, PostgresFetches

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
NOON = datetime(2026, 12, 15, 12, 5, tzinfo=UTC)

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
        conn.execute(
            "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id, "
            "course_shortname) VALUES (%s, '6', 'moodle53', 6, 'DEMO')",
            (ISS,),
        )
        yield conn
        conn.execute("DELETE FROM grading.job")
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    database.execute("DELETE FROM grading.job")
    database.execute("DELETE FROM shared.audit_log")
    return database


def fetches() -> PostgresFetches:
    return PostgresFetches(URL, 5.0, QueueSettings())


def audits(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT actor, action, iss, lti_context_id, object_ids FROM shared.audit_log ORDER BY id"
    ).fetchall()


def test_the_job_and_its_audit_entry_are_written_together(db: Any) -> None:
    key = fetch_key("moodle53", 6, NOON)
    first = fetches().queue(CourseAccess(MENTOR, LINK), key)
    second = fetches().queue(CourseAccess(MENTOR, LINK), key)
    assert first.job_id == second.job_id and (first.new, second.new) == (True, False)
    job = db.execute(
        "SELECT type, site_id, moodle_course_id, idempotency_key, requested_by, status "
        "FROM grading.job"
    ).fetchall()
    assert job == [("fetch", "moodle53", 6, key, "mentor-sub-1", "queued")]
    # Every request is audited, the repeat too, with ids only.
    ids = {"job": str(first.job_id), "site": "moodle53", "course": 6}
    assert audits(db) == [
        ("mentor-sub-1", "fetch", ISS, "6", ids | {"new": 1}),
        ("mentor-sub-1", "fetch", ISS, "6", ids | {"new": 0}),
    ]


def test_an_audit_entry_that_cannot_be_written_leaves_no_job(db: Any) -> None:
    broken = Principal(
        ISS, "bad\nsub", "mentor", "6", None
    )  # the audit log refuses a line break
    with pytest.raises(FetchesDown):
        fetches().queue(CourseAccess(broken, LINK), fetch_key("moodle53", 6, NOON))
    assert db.execute("SELECT count(*) FROM grading.job").fetchone()[0] == 0
    assert audits(db) == []


def test_a_mentor_and_the_command_in_the_same_hour_share_one_job(db: Any) -> None:
    fetches().queue(CourseAccess(MENTOR, LINK), fetch_key("moodle53", 6, NOON))
    out, err = io.StringIO(), io.StringIO()
    code = grading_main(
        CLI_ARGS,
        environ={**ENV, "GRADING_DATABASE_URL": URL},
        transport=lambda: FakeMoodle(),
        out=out,
        err=err,
        now=lambda: NOON,
    )
    assert code == 0 and "already asked for this hour" in out.getvalue()
    assert db.execute("SELECT count(*) FROM grading.job").fetchone()[0] == 1


def test_a_mentor_queues_a_fetch_through_the_service(db: Any) -> None:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        now=lambda: NOON,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    response = web.post("/api/courses/6/fetch", headers=change_headers())
    assert response.status_code == 202 and response.json()["new"] is True
    row = db.execute(
        "SELECT site_id, moodle_course_id, requested_by FROM grading.job"
    ).fetchone()
    assert row == ("moodle53", 6, "mentor-sub-1")  # the site from shared.course_link

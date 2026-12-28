"""A resubmission after a review, end to end on PostgreSQL 16 (FR-G-08; design §5.4, §13 row 24).

The real fetch (with the scripted Moodle of test_fetch_cli.py) and the real decision function are
used. Approval events are append-only, so this file never deletes: its one test makes its own rows
and the migrations are reverted at the end. Skipped unless TEST_DATABASE_URL names an EMPTY
throwaway database and psycopg is installed. Test data only.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_fetch_cli import ENV, FakeMoodle, submission
from test_web_course_access import MENTOR
from test_web_review_route_postgres import drafted

from grading.jobs.fetch_job import fetch_course
from grading.web.course_access import CourseAccess, CourseLink
from grading.web.decision_route import Decision, decide
from moodle_ws import MoodleClient, load_site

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
def db() -> Iterator[Any]:
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")  # the migration runner makes it
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


def fetch(db: Any, moodle: FakeMoodle) -> Any:
    return fetch_course(
        MoodleClient(load_site("moodle53", ENV), moodle), db, "moodle53", 6
    )


def _review_rows(db: Any, version: uuid.UUID) -> dict[str, list[tuple[Any, ...]]]:
    """Everything the review of one version left: its draft sets, drafts and decisions."""
    return {
        "draft_set": db.execute(
            "SELECT id, check_run_id, status, created_at FROM grading.draft_set "
            "WHERE version_id = %s ORDER BY id",
            (version,),
        ).fetchall(),
        "draft": db.execute(
            "SELECT d.id, d.criterion_key, d.score, d.feedback, d.status FROM grading.draft d "
            "JOIN grading.draft_set s ON s.id = d.draft_set_id WHERE s.version_id = %s "
            "ORDER BY d.id",
            (version,),
        ).fetchall(),
        "approval": db.execute(
            "SELECT id, criterion_key, action, approver_sub, before, after, created_at "
            "FROM grading.approval WHERE version_id = %s ORDER BY id",
            (version,),
        ).fetchall(),
    }


def test_a_resubmission_keeps_the_earlier_review_and_drafts_the_new_version(
    db: Any,
) -> None:
    """FR-G-08 end to end: a fetched version is drafted and approved; the learner resubmits; the
    next fetch keeps the earlier draft and approval as they were, marks that version stale so no
    one can decide on it any more, and queues the new version's own draft."""
    db.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES ('moodle53', 6, 84, 'week-2-project', 'mentor-sub-1')"
    )
    fetch(db, FakeMoodle())
    ((first,),) = db.execute("SELECT id FROM grading.submission_version").fetchall()
    drafted(db, first, second="ok")
    access = CourseAccess(MENTOR, CourseLink("moodle53", 6, "DEMO"))
    assert decide(db, access, first, "1", Decision("approve", None))[0] == "saved"
    reviewed = _review_rows(db, first)
    assert [row[2] for row in reviewed["approval"]] == ["approve"]

    resubmitted = submission(21) | {"attemptnumber": 1, "timemodified": 1795700000}
    assert fetch(db, FakeMoodle(rows=[resubmitted])).stored == 1

    rows = db.execute(
        "SELECT id, version_key, state FROM grading.submission_version ORDER BY version_key"
    ).fetchall()
    assert [(key, state) for _, key, state in rows] == [
        ("0:1795610928", "stale"),
        ("1:1795700000", "fetched"),
    ]
    second = rows[1][0]
    # The earlier review is kept exactly as it was: nothing changed, nothing deleted.
    assert _review_rows(db, first) == reviewed
    # The new version has none of it, and its own draft is queued (the test table has no http_ok
    # check, so the fetch queues the draft at once; with one, an http_check job comes first).
    assert _review_rows(db, second) == {"draft_set": [], "draft": [], "approval": []}
    drafts = db.execute(
        "SELECT version_id FROM grading.job WHERE type = 'draft' AND status = 'queued' "
        "ORDER BY created_at"
    ).fetchall()
    assert drafts == [(first,), (second,)]
    # The stale version can no longer be decided on.
    assert decide(db, access, first, "2", Decision("approve", None))[0] == "stale"
    assert _review_rows(db, first) == reviewed

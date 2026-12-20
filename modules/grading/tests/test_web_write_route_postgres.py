"""POST /api/courses/{course}/write against PostgreSQL 16 (FR-G-06; design §6.1, §10.1; PRD OPS-06).

`PostgresWrites` on the migrated throwaway database: what it queues, what it leaves, and that the
jobs and the audit entry are saved together. Skipped without TEST_DATABASE_URL. Test data only.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from test_web_course_access import LINK, MENTOR
from test_write_job_postgres import (
    URL,
    approved,
    decide,
    make_drafts,
    make_version,
    migrated,
    state,
)

from grading.jobs.queue import QueueSettings
from grading.web.course_access import CourseAccess
from grading.web.write_route import PostgresWrites, WritesDown

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
ACCESS = CourseAccess(MENTOR, LINK)  # moodle53, course 6: the course the helpers seed


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    yield from migrated()


def writes(url: str = URL) -> PostgresWrites:
    return PostgresWrites(url, 5.0, QueueSettings())


def fresh(db: Any) -> None:
    """Only this test's versions count: earlier ones are left out as stale, their jobs removed."""
    db.execute("UPDATE grading.submission_version SET state = 'stale'")
    db.execute("DELETE FROM grading.job WHERE type = 'write'")


def write_jobs(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT id, version_id, status, requested_by, run_id FROM grading.job "
        "WHERE type = 'write' ORDER BY created_at"
    ).fetchall()


def audit_rows(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT actor, object_ids FROM shared.audit_log WHERE action = 'write.queue' "
        "ORDER BY id"
    ).fetchall()


def test_only_fully_approved_versions_are_queued_for_the_mentor(database: Any) -> None:
    fresh(database)
    ready = approved(database)
    pending = make_version(database)
    make_drafts(database, pending)  # drafted, not yet reviewed
    over = make_version(database)
    drafts = make_drafts(database, over)
    decide(database, over, drafts, "1", "approve", 7)  # criterion 1 has 6 points
    decide(database, over, drafts, "2", "approve", 3)
    before = len(audit_rows(database))

    run = writes().queue(ACCESS)

    ((job, version, status, requested_by, run_id),) = write_jobs(database)
    assert (version, status, requested_by, run_id) == (
        ready,
        "queued",
        "mentor-sub-1",
        run.run_id,
    )
    assert run.jobs == [job]
    assert (run.waiting, run.done, run.refused) == (1, 0, {"score_out_of_range": 1})
    assert state(database, ready) == "write_queued"
    assert state(database, pending) != "write_queued"
    assert state(database, over) != "write_queued"
    rows = audit_rows(database)
    assert len(rows) == before + 1
    actor, object_ids = rows[-1]
    assert actor == "mentor-sub-1"
    assert object_ids == {
        "run": str(run.run_id),
        "site": "moodle53",
        "course": 6,
        "jobs": 1,
    }


def test_the_same_approval_is_never_queued_twice(database: Any) -> None:
    fresh(database)
    approved(database)
    first = writes().queue(ACCESS)
    second = writes().queue(ACCESS)
    assert (len(first.jobs), len(second.jobs), second.done) == (1, 0, 1)
    assert len(write_jobs(database)) == 1


def test_a_stale_version_is_never_queued(database: Any) -> None:
    fresh(database)
    version = approved(database)
    database.execute(
        "UPDATE grading.submission_version SET state = 'stale' WHERE id = %s",
        (version,),
    )
    run = writes().queue(ACCESS)
    assert run.jobs == [] and write_jobs(database) == []


def test_another_course_is_not_touched(database: Any) -> None:
    fresh(database)
    approved(database)  # course 6
    other = CourseAccess(MENTOR, type(LINK)("moodle53", 7, "OTHER"))
    assert writes().queue(other).jobs == []
    assert write_jobs(database) == []


def test_when_the_audit_fails_no_job_is_left(database: Any) -> None:
    fresh(database)
    version = approved(database)
    before = len(audit_rows(database))
    database.execute(
        "CREATE OR REPLACE FUNCTION shared.refuse_write_queue_audit() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN "
        "IF NEW.action = 'write.queue' THEN RAISE EXCEPTION 'audit refused'; END IF; "
        "RETURN NEW; END $$"
    )
    database.execute(
        "CREATE TRIGGER refuse_write_queue_audit BEFORE INSERT ON shared.audit_log "
        "FOR EACH ROW EXECUTE FUNCTION shared.refuse_write_queue_audit()"
    )
    try:
        with pytest.raises(WritesDown):
            writes().queue(ACCESS)
    finally:
        database.execute("DROP TRIGGER refuse_write_queue_audit ON shared.audit_log")
        database.execute("DROP FUNCTION shared.refuse_write_queue_audit()")
    assert write_jobs(database) == []
    assert state(database, version) == "approved"
    assert len(audit_rows(database)) == before


def test_a_database_that_does_not_answer_is_writes_down() -> None:
    unreachable = "postgresql://nobody:x@127.0.0.1:1/none"
    with pytest.raises(WritesDown):
        writes(unreachable).queue(ACCESS)


def test_each_request_is_its_own_run(database: Any) -> None:
    """The run id is new each time: a second request never reuses the first one's."""
    fresh(database)
    approved(database)
    first = writes().queue(ACCESS)
    approved(database)
    second = writes().queue(ACCESS)
    assert first.run_id != second.run_id and len(second.jobs) == 1
    assert isinstance(second.run_id, uuid.UUID)

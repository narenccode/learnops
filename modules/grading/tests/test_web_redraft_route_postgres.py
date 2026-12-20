"""A mentor's redraft against PostgreSQL 16 (FR-G-03, FR-G-05; design §6.1, §6.4; PRD C3.5, OPS-06).

`PostgresRedrafts` on the migrated throwaway database. Skipped without TEST_DATABASE_URL. Test data
only.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import (
    BASE,
    COOKIE,
    LINK,
    MENTOR,
    Links,
    Sessions,
    change_headers,
)
from test_web_review_route_postgres import (
    URL,
    approve,
    database,
    db,
    drafted,
    listed,
    version,
)

from gateway_session import SESSION_COOKIE
from grading.jobs.queue import QueueSettings
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.redraft_route import PostgresRedrafts, RedraftsDown
from grading.web.review_route import PostgresReviews

__all__ = ["database", "db"]  # the fixtures, shared with the review tests
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


def store() -> PostgresRedrafts:
    return PostgresRedrafts(URL, 5.0, QueueSettings())


def client() -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        course_links=Links(),
        reviews=PostgresReviews(URL, 5.0),
        redrafts=store(),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def redraft(web: TestClient, v: uuid.UUID) -> Any:
    return web.post(f"/api/courses/6/submissions/{v}/redraft", headers=change_headers())


def audits(db: Any) -> list[Any]:
    return db.execute(
        "SELECT object_ids FROM shared.audit_log WHERE action = 'redraft'"
    ).fetchall()


@pytest.mark.parametrize("state", ["drafted", "in_review", "approved"])
def test_a_redraft_discards_the_shown_set_copies_the_checks_and_queues_a_draft(
    db: Any, state: str
) -> None:
    v = version(db, learner=6100 + len(state), state=state)
    old = drafted(db, v)
    decision = approve(db, v, old, "1", 6)
    (old_run, checked_at) = db.execute(
        "SELECT c.check_run_id, c.created_at FROM grading.submission_check c "
        "JOIN grading.draft_set s ON s.check_run_id = c.check_run_id WHERE s.id = %s",
        (old,),
    ).fetchone()
    web = client()
    response = redraft(web, v)
    assert response.status_code == 202
    body = response.json()
    run, job = uuid.UUID(body["check_run"]), uuid.UUID(body["job"])
    assert run != old_run

    assert db.execute(
        "SELECT status, reason_code FROM grading.draft_set WHERE id = %s", (old,)
    ).fetchone() == ("discarded", "redraft")
    # History stays: the drafts and the mentor's approval event are untouched.
    assert db.execute(
        "SELECT count(*) FROM grading.draft WHERE draft_set_id = %s", (old,)
    ).fetchone() == (2,)
    assert db.execute(
        "SELECT id FROM grading.approval WHERE draft_set_id = %s", (old,)
    ).fetchall() == [(decision,)]
    # The new run holds the earlier results with their original time (retention counts from it).
    assert db.execute(
        "SELECT check_key, result, created_at FROM grading.submission_check WHERE check_run_id = %s",
        (run,),
    ).fetchall() == [("1.1", "pass", checked_at)]
    assert db.execute(
        "SELECT state FROM grading.submission_version WHERE id = %s", (v,)
    ).fetchone() == ("checked",)
    assert db.execute(
        "SELECT type, status, version_id, payload ->> 'check_run' FROM grading.job WHERE id = %s",
        (job,),
    ).fetchone() == ("draft", "queued", v, str(run))
    (ids,) = audits(db)[-1]
    assert ids == {
        "version": str(v), "site": "moodle53", "course": 6, "job": str(job),
        "check_run": str(run), "discarded": str(old),
    }  # fmt: skip
    # The review view no longer shows the old set: nothing of it can be written.
    row = listed(web.get("/api/courses/6/submissions").json(), v)
    assert row is not None and row["state"] == "checked" and row["draft"] is None


def test_a_version_without_a_draft_set_gets_a_new_run_and_a_draft(db: Any) -> None:
    v = version(db, learner=6201)
    response = redraft(client(), v)
    assert response.status_code == 202
    run = uuid.UUID(response.json()["check_run"])
    assert db.execute(
        "SELECT count(*) FROM grading.submission_check WHERE check_run_id = %s", (run,)
    ).fetchone() == (0,)
    assert "discarded" not in audits(db)[-1][0]


@pytest.mark.parametrize(
    "state", ["fetched", "checked", "write_queued", "written", "stale"]
)
def test_a_version_in_another_state_is_refused_and_nothing_changes(
    db: Any, state: str
) -> None:
    v = version(db, learner=6300 + len(state), state=state)
    old = drafted(db, v)
    before = audits(db)
    response = redraft(client(), v)
    assert (
        response.status_code == 409 and response.json()["code"] == "redraft_not_allowed"
    )
    assert db.execute(
        "SELECT status FROM grading.draft_set WHERE id = %s", (old,)
    ).fetchone() == ("ok",)
    assert db.execute(
        "SELECT count(*) FROM grading.job WHERE version_id = %s", (v,)
    ).fetchone() == (0,)
    assert audits(db) == before


def test_a_second_redraft_after_the_first_is_refused(db: Any) -> None:
    v = version(db, learner=6401)
    drafted(db, v)
    web = client()
    assert redraft(web, v).status_code == 202
    assert redraft(web, v).status_code == 409  # now `checked`, waiting for its draft
    assert db.execute(
        "SELECT count(*) FROM grading.job WHERE version_id = %s AND type = 'draft'",
        (v,),
    ).fetchone() == (1,)


def test_another_courses_version_is_not_found(db: Any) -> None:
    v = version(db, course=7, learner=6501)
    old = drafted(db, v)
    response = redraft(client(), v)
    assert (
        response.status_code == 404
        and response.json()["code"] == "submission_not_found"
    )
    assert db.execute(
        "SELECT status FROM grading.draft_set WHERE id = %s", (old,)
    ).fetchone() == ("ok",)


def test_without_its_audit_entry_nothing_is_redrafted(db: Any) -> None:
    v = version(db, learner=6601)
    old = drafted(db, v)
    db.execute(
        "CREATE FUNCTION shared.refuse_redraft_audit() RETURNS trigger LANGUAGE plpgsql AS "
        "$$BEGIN RAISE EXCEPTION 'audit refused'; END$$"
    )
    db.execute(
        "CREATE TRIGGER refuse_redraft_audit BEFORE INSERT ON shared.audit_log "
        "FOR EACH ROW EXECUTE FUNCTION shared.refuse_redraft_audit()"
    )
    try:
        with pytest.raises(RedraftsDown):
            store().redraft(CourseAccess(MENTOR, LINK), v)
    finally:
        db.execute("DROP TRIGGER refuse_redraft_audit ON shared.audit_log")
        db.execute("DROP FUNCTION shared.refuse_redraft_audit()")
    assert db.execute(
        "SELECT status FROM grading.draft_set WHERE id = %s", (old,)
    ).fetchone() == ("ok",)
    assert db.execute(
        "SELECT state FROM grading.submission_version WHERE id = %s", (v,)
    ).fetchone() == ("drafted",)
    assert db.execute(
        "SELECT count(*) FROM grading.job WHERE version_id = %s", (v,)
    ).fetchone() == (0,)


def test_a_database_that_does_not_answer_is_redrafts_down() -> None:
    unreachable = PostgresRedrafts(
        "postgresql://nobody:x@127.0.0.1:1/none", 2.0, QueueSettings()
    )
    with pytest.raises(RedraftsDown):
        unreachable.redraft(CourseAccess(MENTOR, LINK), uuid.uuid4())

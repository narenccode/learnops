"""Decisions on one criterion on PostgreSQL 16 (FR-G-05, FR-G-07; design §5.3, §6.1; SEC-09, OPS-06).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. Versions,
drafts and sessions come from the review and course-access tests' helpers. Test data only.
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import (
    BASE,
    COOKIE,
    MENTOR,
    Links,
    Sessions,
    assert_refused,
    change_headers,
)
from test_web_review_route_postgres import drafted, version

from gateway_session import SESSION_COOKIE
from grading.jobs.write_job import approved_version
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess, CourseLink
from grading.web.decision_route import Decision, PostgresDecisions
from grading.web.review_route import PostgresReviews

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
        conn.execute("CREATE SCHEMA shared")  # the migration runner makes it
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
    # Approval events are append-only, so each test makes its own versions.
    database.execute("DELETE FROM shared.audit_log")
    return database


def client() -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        course_links=Links(),
        reviews=PostgresReviews(URL, 5.0),
        decisions=PostgresDecisions(URL, 5.0),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def post(
    v: uuid.UUID, key: str, action: str, body: Any, web: TestClient | None = None
) -> Any:
    return (web or client()).post(
        f"/api/courses/6/submissions/{v}/criteria/{key}/{action}",
        json=body,
        headers=change_headers(),
    )


def saved(v: uuid.UUID, key: str, action: str, **body: Any) -> str:
    response = post(v, key, action, {"based_on_event_id": None, **body})
    assert response.status_code == 200, response.text
    return str(response.json()["event"])


def events(db: Any, v: uuid.UUID) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT criterion_key, action, based_on_event_id, approver_sub, before, after "
        "FROM grading.approval WHERE version_id = %s ORDER BY created_at, criterion_key",
        (v,),
    ).fetchall()


def state(db: Any, v: uuid.UUID) -> str:
    return str(
        db.execute(
            "SELECT state FROM grading.submission_version WHERE id = %s", (v,)
        ).fetchone()[0]
    )


def audit(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT actor, action, object_ids FROM shared.audit_log ORDER BY id"
    ).fetchall()


OPENS = {"score": 6.0, "feedback": "Opens."}
ONE_CHOICE = {"score": 3.0, "feedback": "One choice."}


# --- the four decisions ---------------------------------------------------------------------------


def test_approve_keeps_the_drafted_score_and_feedback_and_is_audited(db: Any) -> None:
    v = version(db, learner=7101)
    drafts = drafted(db, v, second="ok")
    response = post(v, "1", "approve", {"based_on_event_id": None})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["criterion"], body["action"], body["state"]) == (
        "1",
        "approve",
        "drafted",
    )
    assert events(db, v) == [("1", "approve", None, "mentor-sub-1", OPENS, OPENS)]
    assert audit(db) == [
        ("mentor-sub-1", "approval.approve",
         {"version": str(v), "draft_set": str(drafts), "criterion": "1",
          "event": body["event"], "site": "moodle53", "course": 6}),
    ]  # fmt: skip


def test_edit_records_what_changed_from_the_draft(db: Any) -> None:
    v = version(db, learner=7102)
    drafted(db, v)
    saved(v, "2", "edit", score=2.5, feedback="One choice, <b>briefly</b>.")
    ((key, action, based, who, before, after),) = events(db, v)
    assert (key, action, based, who) == ("2", "edit", None, "mentor-sub-1")
    assert (before, after) == (
        ONE_CHOICE,
        {"score": 2.5, "feedback": "One choice, <b>briefly</b>."},
    )


def test_every_criterion_approved_makes_the_version_approved_and_writable(
    db: Any,
) -> None:
    v = version(db, learner=7103)
    db.execute(
        "UPDATE grading.submission_version SET moodle_snapshot = "
        '\'{"attempt_number": 0, "cmid": 812}\'::jsonb WHERE id = %s',
        (v,),
    )
    drafted(db, v)
    saved(v, "1", "approve")
    edit = post(
        v, "2", "edit", {"based_on_event_id": None, "score": 3.5, "feedback": "Two."}
    )
    assert edit.json()["state"] == "approved" and state(db, v) == "approved"
    written = approved_version(
        db, v
    )  # the write worker accepts exactly these decisions
    assert (str(written.total), written.feedback["2"]) == ("9.5", "Two.")


def test_revoke_withdraws_an_approval_and_the_version_goes_back_to_drafted(
    db: Any,
) -> None:
    v = version(db, learner=7104)
    drafted(db, v, second="ok")
    first = saved(v, "1", "approve")
    second = saved(v, "2", "approve")
    assert state(db, v) == "approved"
    response = post(v, "2", "revoke", {"based_on_event_id": second})
    assert response.status_code == 200 and response.json()["state"] == "drafted"
    revoke = events(db, v)[-1]
    assert (revoke[1], str(revoke[2]), revoke[4], revoke[5]) == (
        "revoke",
        second,
        ONE_CHOICE,
        {},
    )
    # Criterion 1 keeps its approval; deciding 2 again starts from the revoke.
    assert post(v, "1", "approve", {"based_on_event_id": first}).json()["code"] == (
        "decision_unchanged"
    )


def test_reject_sets_a_criterion_aside_and_approve_can_follow_it(db: Any) -> None:
    v = version(db, learner=7105)
    drafted(db, v, second="ok")
    rejected = saved(v, "2", "reject")
    assert events(db, v)[-1][4:] == (ONE_CHOICE, {})
    again = post(v, "2", "approve", {"based_on_event_id": rejected})
    assert again.status_code == 200
    assert events(db, v)[-1][1:3] == ("approve", uuid.UUID(rejected))


# --- conflicts: never overwrite a decision the mentor did not see (design §5.3) -----------------------


def test_a_decision_based_on_an_older_event_is_refused_and_nothing_is_saved(
    db: Any,
) -> None:
    v = version(db, learner=7201)
    drafted(db, v, second="ok")
    first = saved(v, "1", "reject")
    post(v, "1", "approve", {"based_on_event_id": first})
    late = post(
        v, "1", "edit", {"based_on_event_id": first, "score": 1, "feedback": "Late."}
    )
    assert_refused(late, 409, "edit_conflict")
    first_again = post(v, "1", "approve", {"based_on_event_id": None})
    assert_refused(first_again, 409, "edit_conflict")
    assert [e[1] for e in events(db, v)] == ["reject", "approve"]


def test_two_mentors_on_the_same_event_save_one_decision(db: Any) -> None:
    v = version(db, learner=7202)
    drafted(db, v, second="ok")
    store = PostgresDecisions(URL, 5.0)
    access = CourseAccess(MENTOR, CourseLink("moodle53", 6, "DEMO"))
    outcomes: list[str] = []
    start = threading.Barrier(2)

    def one(action: str) -> None:
        start.wait()
        outcomes.append(store.decide(access, v, "1", Decision(action, None))[0])

    threads = [threading.Thread(target=one, args=(a,)) for a in ("approve", "reject")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["conflict", "saved"]
    assert len(events(db, v)) == 1


def test_a_newer_draft_than_the_page_showed_is_refused(db: Any) -> None:
    v = version(db, learner=7203)
    shown = drafted(db, v, second="ok")
    drafted(db, v, second="ok")  # a redraft after the page was opened
    response = post(
        v, "1", "approve", {"based_on_event_id": None, "draft_set": str(shown)}
    )
    assert_refused(response, 409, "draft_changed")
    assert events(db, v) == []


# --- refusals ---------------------------------------------------------------------------------


def test_what_cannot_be_decided_is_refused_with_its_reason(db: Any) -> None:
    v = version(db, learner=7301)
    drafted(db, v, second="unavailable")
    assert_refused(
        post(v, "2", "approve", {"based_on_event_id": None}), 409, "no_score"
    )
    assert_refused(
        post(v, "1", "revoke", {"based_on_event_id": None}), 409, "nothing_to_revoke"
    )
    assert_refused(
        post(v, "3", "approve", {"based_on_event_id": None}), 404, "criterion_not_found"
    )
    rejected = saved(v, "1", "reject")
    assert_refused(
        post(v, "1", "reject", {"based_on_event_id": rejected}),
        409,
        "decision_unchanged",
    )
    # An unavailable criterion can still be graded by hand.
    assert (
        post(
            v, "2", "edit", {"based_on_event_id": None, "score": 4, "feedback": ""}
        ).status_code
        == 200
    )


@pytest.mark.parametrize(
    ("state_now", "code"),
    [
        ("stale", "version_stale"),
        ("write_queued", "not_reviewable"),
        ("written", "not_reviewable"),
    ],
)
def test_a_stale_or_written_version_is_refused(
    db: Any, state_now: str, code: str
) -> None:
    v = version(db, learner=7302)
    drafted(db, v, second="ok")
    db.execute(
        "UPDATE grading.submission_version SET state = %s WHERE id = %s", (state_now, v)
    )
    assert_refused(post(v, "1", "approve", {"based_on_event_id": None}), 409, code)
    assert events(db, v) == []


def test_a_version_without_a_usable_draft_set_is_refused(db: Any) -> None:
    v = version(db, learner=7303)
    assert_refused(
        post(v, "1", "approve", {"based_on_event_id": None}), 409, "no_usable_draft"
    )


def test_a_draft_set_the_write_would_not_use_cannot_be_decided(db: Any) -> None:
    # The draft worker stores an unavailable set, with a row per criterion, when the model fails.
    v = version(db, learner=7309)
    drafts = db.execute(
        "INSERT INTO grading.draft_set (version_id, prompt_version, status, reason_code) "
        "VALUES (%s, 'grade_draft/v1', 'unavailable', 'model_unavailable') RETURNING id",
        (v,),
    ).fetchone()[0]
    for key in ("1", "2"):
        db.execute(
            "INSERT INTO grading.draft (draft_set_id, criterion_key, status, flags) "
            "VALUES (%s, %s, 'unavailable', '[\"model_unavailable\"]'::jsonb)",
            (drafts, key),
        )
    body = {"based_on_event_id": None, "score": 4, "feedback": "By hand."}
    assert_refused(post(v, "1", "edit", body), 409, "no_usable_draft")
    assert events(db, v) == []


@pytest.mark.parametrize(
    "body",
    [
        {"based_on_event_id": None, "score": 4.5, "feedback": "Over."},
        {"based_on_event_id": None, "score": -1, "feedback": "Under."},
        {"based_on_event_id": None, "score": True, "feedback": "A boolean."},
        {"based_on_event_id": None, "score": "3", "feedback": "Text."},
        {"based_on_event_id": None, "feedback": "No score."},
    ],
)
def test_an_edit_with_a_bad_score_is_refused(db: Any, body: dict[str, Any]) -> None:
    v = version(db, learner=7304)
    drafted(db, v)
    assert_refused(post(v, "2", "edit", body), 400, "bad_score")
    assert events(db, v) == []


def test_an_edit_with_bad_feedback_is_refused(db: Any) -> None:
    v = version(db, learner=7305)
    drafted(db, v)
    for feedback in ("x" * 10001, None, 7):
        body = {"based_on_event_id": None, "score": 2, "feedback": feedback}
        assert_refused(post(v, "2", "edit", body), 400, "bad_feedback")
    assert (
        post(
            v,
            "2",
            "edit",
            {"based_on_event_id": None, "score": 2, "feedback": "x" * 10000},
        ).status_code
        == 200
    )


def test_a_body_that_cannot_be_read_is_refused_without_repeating_it(db: Any) -> None:
    v = version(db, learner=7306)
    drafted(db, v)
    web = client()
    url = f"/api/courses/6/submissions/{v}/criteria/1/approve"
    for raw in (
        b"not json SECRET-7306",
        b"[1, 2]",
        b'{"based_on_event_id": "SECRET-7306"}',
    ):
        response = web.post(url, content=raw, headers=change_headers())
        assert_refused(response, 400, "bad_decision")
        assert "SECRET-7306" not in response.text
    assert events(db, v) == []


def test_decisions_need_the_csrf_check_and_course_access(db: Any) -> None:
    v = version(db, learner=7307)
    drafted(db, v, second="ok")
    web = client()
    url = f"/api/courses/6/submissions/{v}/criteria/1/approve"
    assert web.post(url, json={"based_on_event_id": None}).status_code == 403
    other = version(db, learner=7308, course=7)
    drafted(db, other, second="ok")
    assert_refused(
        post(other, "1", "approve", {"based_on_event_id": None}, web),
        404,
        "submission_not_found",
    )
    bad = web.post(
        "/api/courses/6/submissions/nope/criteria/1/approve",
        json={},
        headers=change_headers(),
    )
    assert_refused(bad, 404, "submission_not_found")
    assert events(db, v) == [] and events(db, other) == []


def test_the_review_view_shows_each_new_decision_with_the_id_to_send_back(
    db: Any,
) -> None:
    v = version(db, learner=7401)
    drafted(db, v, second="ok")
    event = saved(v, "1", "edit", score=5, feedback="Mostly.")
    detail = client().get(f"/api/courses/6/submissions/{v}").json()
    decision = detail["criteria"][0]["decision"]
    assert (decision["event"], decision["action"], decision["score"]) == (
        event,
        "edit",
        5,
    )
    assert detail["preview"]["text"].startswith("Working demo: 5 / 6\nMostly.")

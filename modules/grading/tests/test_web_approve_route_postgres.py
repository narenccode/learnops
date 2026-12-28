"""Bulk approve on PostgreSQL 16 (FR-G-05, FR-G-07; design §6.1; PRD SEC-09, OPS-06).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Sessions and course links are the fakes of test_web_course_access.py; versions and drafts are
made with the helpers of test_web_review_route_postgres.py. Test data only.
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
from test_web_course_access import BASE, COOKIE, MENTOR, Links, Sessions, change_headers
from test_web_review_route_postgres import approve, drafted, version

from gateway_session import SESSION_COOKIE
from grading.web.app import create_app
from grading.web.approve_route import PostgresApprovals
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess, CourseLink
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
        conn.execute(
            "CREATE SCHEMA shared"
        )  # the migration runner makes it, not a migration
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
    # Approval events are append-only: earlier tests' versions stay, so each test makes its own and
    # moves the earlier ones out of review (approve-unchanged works on the whole course).
    database.execute(
        "UPDATE grading.submission_version SET state = 'stale' WHERE state <> 'stale'"
    )
    database.execute("DELETE FROM shared.audit_log")
    return database


def client() -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        course_links=Links(),
        reviews=PostgresReviews(URL, 5.0),
        approvals=PostgresApprovals(URL, 5.0),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def events(db: Any, v: uuid.UUID) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT criterion_key, action, based_on_event_id, approver_sub, before, after "
        "FROM grading.approval WHERE version_id = %s ORDER BY criterion_key",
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


def approve_all(web: TestClient, v: uuid.UUID, draft_set: Any) -> Any:
    return web.post(
        f"/api/courses/6/submissions/{v}/approve-all?draft_set={draft_set}",
        headers=change_headers(),
    )


# --- approve-all -------------------------------------------------------------------------------


def test_a_clean_version_is_approved_with_one_unchanged_event_per_criterion(
    db: Any,
) -> None:
    v = version(db, learner=6101)
    drafts = drafted(db, v, second="ok")
    response = approve_all(client(), v, drafts)
    assert response.status_code == 200 and response.json() == {
        "version": str(v),
        "state": "approved",
    }
    assert events(db, v) == [
        ("1", "approve", None, "mentor-sub-1", {"score": 6.0, "feedback": "Opens."},
         {"score": 6.0, "feedback": "Opens."}),
        ("2", "approve", None, "mentor-sub-1", {"score": 3.0, "feedback": "One choice."},
         {"score": 3.0, "feedback": "One choice."}),
    ]  # fmt: skip
    assert state(db, v) == "approved"
    assert audit(db) == [
        ("mentor-sub-1", "approval.approve_all",
         {"version": str(v), "draft_set": str(drafts), "criteria": 2, "site": "moodle53",
          "course": 6}),
    ]  # fmt: skip
    detail = client().get(f"/api/courses/6/submissions/{v}").json()
    assert [c["decision"]["action"] for c in detail["criteria"]] == [
        "approve",
        "approve",
    ]


@pytest.mark.parametrize("second", ["flagged", "unavailable"])
def test_a_flagged_or_unavailable_criterion_blocks_approve_all(
    db: Any, second: str
) -> None:
    v = version(db, learner=6201)
    drafts = drafted(db, v, second=second)
    response = approve_all(client(), v, drafts)
    assert response.status_code == 409 and response.json()["code"] == "needs_review"
    assert events(db, v) == [] and audit(db) == [] and state(db, v) == "drafted"


def test_a_newer_draft_than_the_page_showed_is_refused(db: Any) -> None:
    v = version(db, learner=6301)
    shown = drafted(db, v, second="ok")
    drafted(db, v, second="ok")  # a redraft after the page was opened
    response = approve_all(client(), v, shown)
    assert response.status_code == 409 and response.json()["code"] == "draft_changed"
    assert events(db, v) == []


def test_a_discarded_newer_draft_set_does_not_hide_the_one_the_page_showed(
    db: Any,
) -> None:
    v = version(db, learner=6351)
    shown = drafted(db, v, second="ok")
    db.execute(
        "INSERT INTO grading.draft_set (version_id, prompt_version, status, reason_code, "
        "created_at) VALUES (%s, 'grade_draft/v1', 'discarded', 'discarded_by_mentor', "
        "now() + interval '1 minute')",
        (v,),
    )
    response = approve_all(client(), v, shown)
    assert response.status_code == 200 and state(db, v) == "approved"


def test_a_version_already_decided_is_not_approved_twice(db: Any) -> None:
    v = version(db, learner=6401)
    drafts = drafted(db, v, second="ok")
    web = client()
    assert approve_all(web, v, drafts).status_code == 200
    again = approve_all(web, v, drafts)
    assert again.status_code == 409 and again.json()["code"] == "already_decided"
    assert len(events(db, v)) == 2


def test_one_criterion_decided_by_hand_blocks_approve_all(db: Any) -> None:
    v = version(db, learner=6501)
    drafts = drafted(db, v, second="ok")
    approve(db, v, drafts, "1", 6)
    response = approve_all(client(), v, drafts)
    assert response.status_code == 409 and response.json()["code"] == "already_decided"
    assert len(events(db, v)) == 1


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
    v = version(db, learner=6601)
    drafts = drafted(db, v, second="ok")
    db.execute(
        "UPDATE grading.submission_version SET state = %s WHERE id = %s", (state_now, v)
    )
    response = approve_all(client(), v, drafts)
    assert response.status_code == 409 and response.json()["code"] == code
    assert events(db, v) == []


def test_approve_all_needs_the_csrf_check_course_access_and_a_draft_set(
    db: Any,
) -> None:
    v = version(db, learner=6701)
    drafts = drafted(db, v, second="ok")
    web = client()
    no_csrf = web.post(f"/api/courses/6/submissions/{v}/approve-all?draft_set={drafts}")
    assert no_csrf.status_code == 403
    other = version(db, learner=6702, course=7)
    other_set = drafted(db, other, second="ok")
    assert approve_all(web, other, other_set).status_code == 404
    for bad in ("", "not-a-uuid", "x" * 36):
        response = approve_all(web, v, bad)
        assert (
            response.status_code == 400 and response.json()["code"] == "bad_draft_set"
        )
        assert not bad or bad not in response.text
    assert events(db, v) == [] and events(db, other) == []


def test_two_mentors_at_once_approve_a_version_once(db: Any) -> None:
    v = version(db, learner=6801)
    drafts = drafted(db, v, second="ok")
    store = PostgresApprovals(URL, 5.0)
    access = CourseAccess(MENTOR, CourseLink("moodle53", 6, "DEMO"))
    outcomes: list[str] = []
    start = threading.Barrier(2)

    def one() -> None:
        start.wait()
        outcomes.append(store.approve_all(access, v, drafts))

    threads = [threading.Thread(target=one) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert sorted(outcomes) == ["already_decided", "approved"]
    assert len(events(db, v)) == 2 and len(audit(db)) == 1


# --- approve-unchanged ---------------------------------------------------------------------------


def test_approve_unchanged_approves_only_clean_undecided_versions(db: Any) -> None:
    clean_a, clean_b = version(db, learner=6901), version(db, learner=6902)
    drafted(db, clean_a, second="ok")
    drafted(db, clean_b, second="ok")
    flagged = version(db, learner=6903)
    drafted(db, flagged, second="flagged")
    unavailable = version(db, learner=6904)
    drafted(db, unavailable, second="unavailable")
    decided = version(db, learner=6905)
    approve(db, decided, drafted(db, decided, second="ok"), "1", 6)
    no_draft = version(db, learner=6906, state="fetched")
    other_course = version(db, learner=6907, course=7)
    drafted(db, other_course, second="ok")

    web = client()
    response = web.post("/api/courses/6/approve-unchanged", headers=change_headers())
    assert response.status_code == 200
    body = response.json()
    assert body["approved"] == 2 and sorted(body["versions"]) == sorted(
        [str(clean_a), str(clean_b)]
    )
    assert body["skipped"] == {
        "flagged": 1, "unavailable": 1, "already_decided": 1, "no_draft": 1,
    }  # fmt: skip
    assert state(db, clean_a) == state(db, clean_b) == "approved"
    for untouched in (flagged, unavailable, no_draft, other_course):
        assert events(db, untouched) == []
    assert len(events(db, decided)) == 1
    assert [row[1] for row in audit(db)] == ["approval.approve_unchanged"] * 2

    again = web.post(
        "/api/courses/6/approve-unchanged", headers=change_headers()
    ).json()
    assert again["approved"] == 0 and len(events(db, clean_a)) == 2


def flag(
    db: Any, one: uuid.UUID, other: uuid.UUID, *, acknowledged: bool = False
) -> None:
    a, b = sorted((one, other))
    db.execute(
        "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, kind, "
        "method_version, acknowledged_by, acknowledged_at) VALUES (%s, %s, 0.7, 0.4, 'report', "
        "'k7w4', %s, CASE WHEN %s THEN now() END)",
        (a, b, "mentor-sub-1" if acknowledged else None, acknowledged),
    )


@pytest.mark.parametrize("side", ["first", "second"])
def test_an_unacknowledged_similarity_flag_blocks_approve_all_on_either_side(
    db: Any, side: str
) -> None:
    one, other = version(db, learner=7101), version(db, learner=7102)
    drafts = {v: drafted(db, v, second="ok") for v in (one, other)}
    flag(db, one, other)
    v = one if side == "first" else other
    response = approve_all(client(), v, drafts[v])
    assert response.status_code == 409
    assert response.json()["code"] == "similarity_not_acknowledged"
    assert events(db, v) == [] and audit(db) == [] and state(db, v) == "drafted"


def test_an_acknowledged_flag_no_longer_blocks_approve_all(db: Any) -> None:
    one, other = version(db, learner=7201), version(db, learner=7202)
    drafts = drafted(db, one, second="ok")
    drafted(db, other, second="ok")
    flag(db, one, other, acknowledged=True)
    assert approve_all(client(), one, drafts).status_code == 200
    assert state(db, one) == "approved"


def test_approve_unchanged_skips_versions_with_an_unacknowledged_flag(db: Any) -> None:
    clean = version(db, learner=7301)
    drafted(db, clean, second="ok")
    one, other = version(db, learner=7302), version(db, learner=7303)
    drafted(db, one, second="ok")
    drafted(db, other, second="ok")
    flag(db, one, other)
    seen_a, seen_b = version(db, learner=7304), version(db, learner=7305)
    drafted(db, seen_a, second="ok")
    drafted(db, seen_b, second="ok")
    flag(db, seen_a, seen_b, acknowledged=True)
    body = (
        client()
        .post("/api/courses/6/approve-unchanged", headers=change_headers())
        .json()
    )
    assert sorted(body["versions"]) == sorted(map(str, (clean, seen_a, seen_b)))
    assert body["skipped"] == {"similar": 2}
    assert events(db, one) == events(db, other) == []
    assert state(db, one) == state(db, other) == "drafted"


def test_approve_unchanged_needs_the_csrf_check(db: Any) -> None:
    v = version(db, learner=7001)
    drafted(db, v, second="ok")
    assert client().post("/api/courses/6/approve-unchanged").status_code == 403
    assert events(db, v) == []

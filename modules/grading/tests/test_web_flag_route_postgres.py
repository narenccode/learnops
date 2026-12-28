"""Similarity flags in the review view, and their acknowledgement, against PostgreSQL 16 (FR-G-04;
design §3.1, §6.1; PRD C3.11, OPS-06).

`PostgresReviews` and `PostgresFlags` on the migrated throwaway database. Skipped without
TEST_DATABASE_URL. Test data only.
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
from test_web_review_route_postgres import URL, database, db, listed, version

from gateway_session import SESSION_COOKIE
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.flag_route import FlagsDown, PostgresFlags
from grading.web.review_route import PostgresReviews

__all__ = ["database", "db"]  # the fixtures, shared with the review tests
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


def flag(db: Any, one: uuid.UUID, other: uuid.UUID, score: float = 0.72) -> uuid.UUID:
    a, b = sorted((one, other))
    return db.execute(
        "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, kind, "
        "method_version) VALUES (%s, %s, %s, 0.4, 'report', 'k7w4') RETURNING id",
        (a, b, score),
    ).fetchone()[0]


def client() -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        course_links=Links(),
        reviews=PostgresReviews(URL, 5.0),
        flags=PostgresFlags(URL, 5.0),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def acknowledge(web: TestClient, flag_id: uuid.UUID) -> Any:
    return web.post(
        f"/api/courses/6/flags/{flag_id}/acknowledge", headers=change_headers()
    )


def audit_rows(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT actor, object_ids FROM shared.audit_log WHERE action = 'flag.acknowledge'"
    ).fetchall()


def test_both_learners_see_the_flag_until_a_mentor_acknowledges_it(db: Any) -> None:
    mine, theirs = version(db, learner=5101), version(db, learner=5102)
    flag_id = flag(db, mine, theirs)
    web = client()
    body = web.get("/api/courses/6/submissions").json()
    assert listed(body, mine)["similar"] == 1 and listed(body, theirs)["similar"] == 1

    detail = web.get(f"/api/courses/6/submissions/{mine}").json()
    assert detail["similarity"] == [
        {
            "flag": str(flag_id),
            "kind": "report",
            "score": 0.72,
            "threshold": 0.4,
            "other_version": str(theirs),
            "other_learner": 5102,
            "other_state": "drafted",
            "acknowledged_at": None,
        }
    ]

    response = acknowledge(web, flag_id)
    assert response.status_code == 200 and response.json()["flag"] == str(flag_id)
    body = web.get("/api/courses/6/submissions").json()
    assert listed(body, mine)["similar"] == 0 and listed(body, theirs)["similar"] == 0
    detail = web.get(f"/api/courses/6/submissions/{theirs}").json()
    (shown,) = detail["similarity"]
    # The flag stays shown, with when; who acknowledged it (an LTI sub) never leaves the database.
    assert shown["acknowledged_at"] is not None and shown["other_learner"] == 5101
    assert "mentor-sub" not in str(detail)
    stored = db.execute(
        "SELECT acknowledged_by, score FROM grading.similarity_flag WHERE id = %s",
        (flag_id,),
    ).fetchone()
    assert stored == ("mentor-sub-1", 0.72)
    assert audit_rows(db) == [
        ("mentor-sub-1", {"flag": str(flag_id), "site": "moodle53", "course": 6})
    ]


def test_a_flag_is_acknowledged_once(db: Any) -> None:
    flag_id = flag(db, version(db, learner=5201), version(db, learner=5202))
    web = client()
    assert acknowledge(web, flag_id).status_code == 200
    second = acknowledge(web, flag_id)
    assert second.status_code == 409
    assert second.json()["code"] == "flag_already_acknowledged"
    assert len(audit_rows(db)) == 1


def test_another_courses_flag_is_not_found(db: Any) -> None:
    flag_id = flag(db, version(db, course=7), version(db, course=7, learner=22))
    response = acknowledge(client(), flag_id)
    assert response.status_code == 404 and response.json()["code"] == "flag_not_found"
    assert db.execute(
        "SELECT acknowledged_at FROM grading.similarity_flag WHERE id = %s", (flag_id,)
    ).fetchone() == (None,)


def test_without_its_audit_entry_nothing_is_acknowledged(db: Any) -> None:
    flag_id = flag(db, version(db, learner=5301), version(db, learner=5302))
    db.execute(
        "CREATE FUNCTION shared.refuse_flag_audit() RETURNS trigger LANGUAGE plpgsql AS "
        "$$BEGIN RAISE EXCEPTION 'audit refused'; END$$"
    )
    db.execute(
        "CREATE TRIGGER refuse_flag_audit BEFORE INSERT ON shared.audit_log "
        "FOR EACH ROW EXECUTE FUNCTION shared.refuse_flag_audit()"
    )
    try:
        with pytest.raises(FlagsDown):
            PostgresFlags(URL, 5.0).acknowledge(CourseAccess(MENTOR, LINK), flag_id)
    finally:
        db.execute("DROP TRIGGER refuse_flag_audit ON shared.audit_log")
        db.execute("DROP FUNCTION shared.refuse_flag_audit()")
    assert db.execute(
        "SELECT acknowledged_at FROM grading.similarity_flag WHERE id = %s", (flag_id,)
    ).fetchone() == (None,)


def test_a_database_that_does_not_answer_is_flags_down() -> None:
    unreachable = PostgresFlags("postgresql://nobody:x@127.0.0.1:1/none", 2.0)
    with pytest.raises(FlagsDown):
        unreachable.acknowledge(CourseAccess(MENTOR, LINK), uuid.uuid4())

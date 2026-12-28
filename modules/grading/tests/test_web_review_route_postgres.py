"""The review view's read routes on PostgreSQL 16 (FR-G-05; design §6.1, §6.4; PRD SEC-02, OPS-06).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Sessions and course links are the fakes of test_web_course_access.py. Test data only.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import BASE, COOKIE, ISS, MENTOR, Links, Sessions

from gateway_session import SESSION_COOKIE, Principal
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess, CourseLink
from grading.web.review_route import PAGE_SIZE, PostgresReviews

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
TABLE = {
    "points_total": 10,
    "criteria": [
        {"name": "Working demo", "points": 6, "full_marks_when": "It opens.",
         "checks": [{"name": "http_ok", "argument": "demo_url"}]},
        {"name": "Report", "points": 4, "full_marks_when": "Two choices.", "checks": []},
    ],
}  # fmt: skip
QUOTE = "I chose a queue because <b>jobs</b> are slow"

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
    # Approval events are append-only (a trigger refuses DELETE), so each test uses new versions
    # and only the tables that allow it are cleared.
    database.execute("DELETE FROM shared.audit_log")
    return database


def version(
    db: Any, *, learner: int = 21, idnumber: str = "week-2", course: int = 6,
    site: str = "moodle53", state: str = "drafted",
) -> uuid.UUID:  # fmt: skip
    snapshot = db.execute(
        "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, assignment_idnumber, "
        "table_hash, parsed) VALUES (%s, %s, %s, %s, %s::jsonb) RETURNING id",
        (site, course, idnumber, uuid.uuid4().hex * 2, json.dumps(TABLE)),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id, state) VALUES "
        "(%s, %s, %s, %s, %s, '{}'::jsonb, %s, %s) RETURNING id",
        (
            site,
            course,
            idnumber,
            learner,
            f"0:{uuid.uuid4().int % 10**9}",
            snapshot,
            state,
        ),
    ).fetchone()[0]


def drafted(db: Any, v: uuid.UUID, *, second: str = "flagged") -> uuid.UUID:
    """A check run, a draft set and two drafts: criterion 1 ok, criterion 2 `second`."""
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", (v,)
    ).fetchone()[0]
    db.execute(
        "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, "
        "result, evidence, learner_originated, duration_ms) VALUES (%s, '1.1', 'http_ok', "
        "'demo_url', 'pass', 'HTTP 200 in 412 ms', false, 412)",
        (run,),
    )
    drafts = db.execute(
        "INSERT INTO grading.draft_set (version_id, check_run_id, prompt_version, status) "
        "VALUES (%s, %s, 'grade_draft/v1', 'ok') RETURNING id",
        (v, run),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO grading.draft (draft_set_id, criterion_key, score, evidence, feedback, status) "
        "VALUES (%s, '1', 6, '[{\"kind\": \"check\", \"id\": \"1.1\"}]'::jsonb, 'Opens.', 'ok')",
        (drafts,),
    )
    if second == "unavailable":
        db.execute(
            "INSERT INTO grading.draft (draft_set_id, criterion_key, status, flags) "
            "VALUES (%s, '2', 'unavailable', '[\"no_evidence\"]'::jsonb)",
            (drafts,),
        )
    else:
        db.execute(
            "INSERT INTO grading.draft (draft_set_id, criterion_key, score, evidence, feedback, "
            "status, flags) VALUES (%s, '2', 3, %s::jsonb, 'One choice.', %s, %s::jsonb)",
            (
                drafts,
                json.dumps(
                    [{"kind": "excerpt", "id": "excerpt:report", "quote": QUOTE}]
                ),
                second,
                json.dumps(["judgement_not_checked"] if second == "flagged" else []),
            ),
        )
    return drafts


def approve(
    db: Any, v: uuid.UUID, drafts: uuid.UUID, key: str, score: int
) -> uuid.UUID:
    return db.execute(
        "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
        "approver_sub, before, after) VALUES (%s, %s, %s, 'approve', 'mentor-sub-1', '{}'::jsonb, "
        "%s::jsonb) RETURNING id",
        (v, drafts, key, json.dumps({"score": score, "feedback": "Opens."})),
    ).fetchone()[0]


def client(principal: Principal = MENTOR) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(principal),
        course_links=Links(),
        reviews=PostgresReviews(URL, 5.0),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def listed(body: dict[str, Any], v: uuid.UUID) -> dict[str, Any] | None:
    return next((s for s in body["submissions"] if s["version"] == str(v)), None)


# --- the list ------------------------------------------------------------------------------------


def test_the_list_shows_current_versions_with_their_draft_summary(db: Any) -> None:
    v = version(db, learner=4101)
    drafted(db, v)
    bare = version(db, learner=4102, state="fetched")
    response = client().get("/api/courses/6/submissions")
    assert (
        response.status_code == 200 and response.headers["cache-control"] == "no-store"
    )
    body = response.json()
    assert listed(body, v) == {
        "version": str(v), "assignment": "week-2", "learner": 4101, "state": "drafted",
        "draft": "ok", "draft_total": 9, "flagged": 1, "unavailable": 0, "similar": 0,
    }  # fmt: skip
    assert listed(body, bare) == {
        "version": str(bare), "assignment": "week-2", "learner": 4102, "state": "fetched",
        "draft": None, "draft_total": None, "flagged": 0, "unavailable": 0, "similar": 0,
    }  # fmt: skip


def test_a_draft_with_an_unavailable_criterion_has_no_total(db: Any) -> None:
    v = version(db, learner=4201)
    drafted(db, v, second="unavailable")
    row = listed(client().get("/api/courses/6/submissions").json(), v)
    assert row is not None and (row["draft_total"], row["unavailable"]) == (None, 1)


def test_stale_versions_and_other_courses_and_sites_are_not_listed(db: Any) -> None:
    stale = version(db, learner=4301, state="stale")
    other_course = version(db, learner=4302, course=7)
    other_site = version(db, learner=4303, site="moodle45")
    body = client().get("/api/courses/6/submissions").json()
    for hidden in (stale, other_course, other_site):
        assert listed(body, hidden) is None


def test_the_list_is_paged_and_a_bad_page_is_refused_without_repeating_it(
    db: Any,
) -> None:
    for i in range(PAGE_SIZE + 3):
        version(db, learner=5000 + i, idnumber="zz-paging")
    web = client()
    first = web.get("/api/courses/6/submissions").json()
    total = first["total"]
    assert total >= PAGE_SIZE + 3 and len(first["submissions"]) == PAGE_SIZE
    last_page = (total + PAGE_SIZE - 1) // PAGE_SIZE
    last = web.get(f"/api/courses/6/submissions?page={last_page}").json()
    assert len(last["submissions"]) == total - (last_page - 1) * PAGE_SIZE
    # Past the last page: no rows, but the course's total is still reported (review of #503).
    beyond = web.get(f"/api/courses/6/submissions?page={last_page + 1}").json()
    assert beyond["submissions"] == [] and beyond["total"] == total
    for bad in ("0", "-1", "two", "1e3", "9999999"):
        response = web.get(f"/api/courses/6/submissions?page={bad}")
        assert response.status_code == 400 and bad not in response.text
        assert response.json()["code"] == "bad_page"


# --- one submission ------------------------------------------------------------------------------


def test_a_submission_shows_criteria_drafts_checks_and_the_current_decision(
    db: Any,
) -> None:
    v = version(db, learner=4401)
    drafts = drafted(db, v)
    event = approve(db, v, drafts, "1", 6)
    response = client().get(f"/api/courses/6/submissions/{v}")
    assert (
        response.status_code == 200 and response.headers["cache-control"] == "no-store"
    )
    body = response.json()
    assert (body["learner"], body["state"], body["points_total"]) == (
        4401,
        "drafted",
        10,
    )
    assert body["draft_set"]["prompt_version"] == "grade_draft/v1"
    first, second = body["criteria"]
    assert (first["key"], first["name"], first["points"], first["judgement_only"]) == (
        "1", "Working demo", 6, False,
    )  # fmt: skip
    assert first["draft"] == {
        "score": 6, "status": "ok", "flags": [],
        "evidence": [{"kind": "check", "id": "1.1"}], "feedback": "Opens.",
    }  # fmt: skip
    assert first["checks"] == [
        {"key": "1.1", "name": "http_ok", "arg": "demo_url", "result": "pass", "reason": None,
         "evidence": "HTTP 200 in 412 ms", "learner_originated": False},
    ]  # fmt: skip
    assert (
        first["decision"]["event"] == str(event)
        and first["decision"]["action"] == "approve"
    )
    assert second["judgement_only"] and second["decision"] is None
    # Learner text is returned as data, unchanged; the page escapes it.
    assert second["draft"]["evidence"][0]["quote"] == QUOTE


def test_the_latest_event_is_the_decision_shown(db: Any) -> None:
    v = version(db, learner=4501)
    drafts = drafted(db, v)
    first = approve(db, v, drafts, "1", 6)
    later = db.execute(
        "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
        "based_on_event_id, approver_sub, before, after) VALUES (%s, %s, '1', 'edit', %s, "
        "'mentor-sub-1', '{}'::jsonb, '{\"score\": 4.5, \"feedback\": \"Mostly.\"}'::jsonb) "
        "RETURNING id",
        (v, drafts, first),
    ).fetchone()[0]
    decision = (
        client()
        .get(f"/api/courses/6/submissions/{v}")
        .json()["criteria"][0]["decision"]
    )
    assert (decision["event"], decision["action"], decision["score"]) == (
        str(later),
        "edit",
        4.5,
    )


def test_opening_a_submission_is_audited_as_an_access_event_with_ids_only(
    db: Any,
) -> None:
    v = version(db, learner=4601)
    drafted(db, v)
    client().get(f"/api/courses/6/submissions/{v}")
    rows = db.execute(
        "SELECT actor, action, iss, lti_context_id, object_ids FROM shared.audit_log"
    ).fetchall()
    assert rows == [
        ("mentor-sub-1", "submission.view", ISS, "6",
         {"version": str(v), "site": "moodle53", "course": 6}),
    ]  # fmt: skip


def test_another_courses_or_sites_submission_is_not_found(db: Any) -> None:
    web = client()
    for v in (
        version(db, learner=4701, course=7),
        version(db, learner=4702, site="moodle45"),
    ):
        response = web.get(f"/api/courses/6/submissions/{v}")
        assert response.status_code == 404
        assert response.json()["code"] == "submission_not_found"
    assert web.get("/api/courses/6/submissions/not-a-uuid").status_code == 404
    store = PostgresReviews(URL, 5.0)
    v = version(db, learner=4703)
    assert (
        store.submission(CourseAccess(MENTOR, CourseLink("moodle53", 7, "X")), v)
        is None
    )
    assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone() == (0,)


def test_a_course_the_session_did_not_launch_is_refused_before_any_read(
    db: Any,
) -> None:
    response = client().get("/api/courses/7/submissions")
    assert response.status_code == 404 and response.json()["code"] == "course_not_found"


def test_a_database_that_does_not_answer_is_503_and_logs_the_error_type_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        course_links=Links(),
        reviews=PostgresReviews("postgresql://nobody:secret-pw@127.0.0.1:1/none", 1.0),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    with caplog.at_level(logging.WARNING, logger="grading.web"):
        response = web.get("/api/courses/6/submissions")
    assert response.status_code == 503
    assert response.json()["code"] == "database_unavailable"
    assert "secret-pw" not in caplog.text and "secret-pw" not in response.text


# --- discarded draft sets leave the review view (design §6.2; review of #503) --------------------


def discarded(db: Any, v: uuid.UUID, minutes: int = 1) -> uuid.UUID:
    return db.execute(
        "INSERT INTO grading.draft_set (version_id, prompt_version, status, reason_code, "
        "created_at) VALUES (%s, 'grade_draft/v1', 'discarded', 'discarded_by_mentor', "
        "now() + make_interval(mins => %s)) RETURNING id",
        (v, minutes),
    ).fetchone()[0]


def test_a_discarded_latest_set_falls_back_to_the_latest_active_set(db: Any) -> None:
    v = version(db, learner=4807)
    kept = drafted(db, v)
    hidden = discarded(db, v)
    row = listed(client().get("/api/courses/6/submissions").json(), v)
    assert row is not None and row["draft"] == "ok"
    response = client().get(f"/api/courses/6/submissions/{v}")
    assert response.status_code == 200
    assert response.json()["draft_set"]["id"] == str(kept)
    assert str(hidden) not in response.text


def test_a_version_with_only_discarded_sets_has_no_current_draft_set(db: Any) -> None:
    v = version(db, learner=4808)
    hidden = discarded(db, v)
    row = listed(client().get("/api/courses/6/submissions").json(), v)
    assert row is not None and row["draft"] is None
    response = client().get(f"/api/courses/6/submissions/{v}")
    assert response.status_code == 200
    body = response.json()
    assert body["draft_set"] is None
    assert all(c["draft"] is None for c in body["criteria"])
    assert str(hidden) not in response.text


# --- the preview (design §6.1, §9.5; G3) ---------------------------------------------------------


def detail(v: uuid.UUID) -> dict[str, Any]:
    response = client().get(f"/api/courses/6/submissions/{v}")
    assert response.status_code == 200
    return dict(response.json())


def event(
    db: Any, v: uuid.UUID, drafts: uuid.UUID, key: str, action: str,
    after: dict[str, Any], based_on: uuid.UUID | None = None,
) -> uuid.UUID:  # fmt: skip
    return db.execute(
        "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
        "based_on_event_id, approver_sub, before, after) VALUES (%s, %s, %s, %s, %s, "
        "'mentor-sub-1', '{}'::jsonb, %s::jsonb) RETURNING id",
        (v, drafts, key, action, based_on, json.dumps(after)),
    ).fetchone()[0]


def test_before_any_decision_the_preview_is_built_from_the_drafts(db: Any) -> None:
    v = version(db, learner=4801)
    drafted(db, v)
    assert detail(v)["preview"] == {
        "total": 9,
        "points_total": 10,
        "text": "Working demo: 6 / 6\nOpens.\n\nReport: 3 / 4\nOne choice.",
    }


def test_a_decision_replaces_the_draft_in_the_preview(db: Any) -> None:
    v = version(db, learner=4802)
    drafts = drafted(db, v)
    event(
        db,
        v,
        drafts,
        "2",
        "edit",
        {"score": 2.5, "feedback": "One choice, <i>briefly</i>."},
    )
    preview = detail(v)["preview"]
    assert preview["total"] == 8.5
    # Learner and mentor text stays data: the page escapes it.
    assert preview["text"].endswith("Report: 2.5 / 4\nOne choice, <i>briefly</i>.")


def test_a_rejected_criterion_or_one_without_a_score_has_no_preview(db: Any) -> None:
    rejected = version(db, learner=4803)
    drafts = drafted(db, rejected)
    event(db, rejected, drafts, "2", "reject", {})
    unscored = version(db, learner=4804)
    drafted(db, unscored, second="unavailable")
    assert (detail(rejected)["preview"], detail(unscored)["preview"]) == (None, None)


def test_a_decided_score_out_of_range_has_no_preview(db: Any) -> None:
    v = version(db, learner=4805)
    drafts = drafted(db, v)
    event(db, v, drafts, "2", "edit", {"score": 5, "feedback": "Too many."})
    assert detail(v)["preview"] is None


def test_an_unavailable_draft_set_has_no_preview(db: Any) -> None:
    v = version(db, learner=4806)
    db.execute(
        "INSERT INTO grading.draft_set (version_id, prompt_version, status, reason_code) "
        "VALUES (%s, 'grade_draft/v1', 'unavailable', 'model_unavailable')",
        (v,),
    )
    body = detail(v)
    assert body["draft_set"]["status"] == "unavailable" and body["preview"] is None


def test_once_every_criterion_is_approved_the_preview_is_exactly_what_the_write_sends(
    db: Any,
) -> None:
    from grading.jobs.write_job import approved_version, grade_text

    v = version(db, learner=4808)
    db.execute(
        "UPDATE grading.submission_version SET moodle_snapshot = %s::jsonb WHERE id = %s",
        (json.dumps({"attempt_number": 0, "cmid": 812}), v),
    )
    drafts = drafted(db, v)
    approve(db, v, drafts, "1", 6)
    event(
        db,
        v,
        drafts,
        "2",
        "edit",
        {"score": 3.5, "feedback": "Two choices, one explained."},
    )
    preview = detail(v)["preview"]
    written = approved_version(db, v)
    assert preview["text"] == written.comment()
    assert (str(preview["total"]), preview["points_total"]) == (
        grade_text(written.total),
        written.points,
    )


# --- the latest write attempt and whether it can be retried (design §10.1; PRD C3.8) -------------


def attempt(
    db: Any, v: uuid.UUID, status: str, code: str | None = None, key: str | None = None
) -> uuid.UUID:
    drafts = db.execute(
        "INSERT INTO grading.draft_set (version_id, status, prompt_version) "
        "VALUES (%s, 'ok', 'grade_draft/v1') RETURNING id",
        (v,),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO grading.write_attempt (version_id, draft_set_id, idempotency_key, intended, "
        "moodle_snapshot, status, error_code, finished_at) VALUES (%s, %s, %s, '{}'::jsonb, "
        "'{}'::jsonb, %s, %s, CASE WHEN %s = 'intent' THEN NULL ELSE now() END) RETURNING id",
        (v, drafts, key or f"write:{v}:{uuid.uuid4().hex}", status, code, status),
    ).fetchone()[0]


def write_of(v: uuid.UUID) -> Any:
    response = client().get(f"/api/courses/6/submissions/{v}")
    assert response.status_code == 200
    return response.json()["write"]


def test_a_version_never_written_has_no_write(db: Any) -> None:
    assert write_of(version(db, learner=4701, state="approved")) is None


@pytest.mark.parametrize(
    ("state", "status", "code", "retryable"),
    [
        ("refused", "refused", "refused_locked", True),
        ("write_unknown", "unknown", "worker_lost", True),
        ("write_unknown", "unknown", "needs_mentor_confirmation", False),
        ("written", "written", None, False),
        ("conflict", "mismatch", "not_verified", False),
        (
            "write_queued",
            "refused",
            "refused_locked",
            False,
        ),  # a retry is already queued
        ("stale", "refused", "refused_locked", False),
    ],
    ids=[
        "refused",
        "unknown",
        "mentor-confirms",
        "written",
        "mismatch",
        "retry-queued",
        "stale",
    ],
)
def test_the_latest_attempt_is_shown_with_whether_it_can_be_retried(
    db: Any, state: str, status: str, code: str | None, retryable: bool
) -> None:
    v = version(db, learner=4702, state=state)
    first = attempt(db, v, status, code)
    shown = write_of(v)
    assert shown is not None
    assert (shown["attempt"], shown["status"], shown["error_code"]) == (
        str(first),
        status,
        code,
    )
    assert shown["retryable"] is retryable and shown["at"]


def test_only_the_newest_attempt_is_shown(db: Any) -> None:
    v = version(db, learner=4703, state="refused")
    attempt(db, v, "refused", "refused_locked")
    newest = attempt(db, v, "unknown", "worker_lost")
    assert write_of(v)["attempt"] == str(newest)

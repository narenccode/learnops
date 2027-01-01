"""Job progress and cancellation on PostgreSQL 16 (design §6.1, §6.4; UI-04, OPS-06)."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import BASE, COOKIE, ISS, MENTOR, Sessions, change_headers

from gateway_session import SESSION_COOKIE, Principal
from grading.jobs.queue import JobQueue, JobRequest, QueueSettings
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess, CourseLink
from grading.web.jobs_route import PostgresJobs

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
        conn.execute("CREATE SCHEMA shared")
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
    database.execute("DELETE FROM grading.worker_heartbeat")
    database.execute("DELETE FROM shared.audit_log")
    return database


def queue(db: Any, *, course_id: int = 6, site_id: str = "moodle53") -> uuid.UUID:
    job = JobQueue(db, QueueSettings()).enqueue(
        JobRequest(
            run_id=uuid.uuid4(),
            type="fetch",
            site_id=site_id,
            moodle_course_id=course_id,
            idempotency_key=f"fetch:{site_id}:{course_id}:all:{uuid.uuid4()}",
            requested_by="mentor-sub-1",
        )
    )
    return job.id


def client(job_store: PostgresJobs, principal: Principal = MENTOR) -> TestClient:
    from test_web_course_access import Links

    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(principal),
        course_links=Links(),
        jobs=job_store,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def test_progress_reads_status_and_matching_worker_heartbeat(db: Any) -> None:
    job_id = queue(db)
    db.execute(
        "UPDATE grading.job SET status = 'running', lease_owner = 'fetch@tools-1#ab12', "
        "lease_expires_at = now() + interval '2 minutes' WHERE id = %s",
        (job_id,),
    )
    db.execute(
        "INSERT INTO grading.worker_heartbeat (worker, host) VALUES ('fetch', 'tools-1')"
    )
    response = client(PostgresJobs(URL, 5.0)).get(f"/api/courses/6/jobs/{job_id}")
    assert response.status_code == 200
    body = response.json()
    assert (body["job"], body["type"], body["status"]) == (
        str(job_id),
        "fetch",
        "running",
    )
    assert (body["attempts"], body["max_attempts"]) == (0, 5)
    assert body["worker_last_seen"] is not None
    assert "payload" not in body and "lease_owner" not in body


def test_job_not_found_for_another_course_or_site(db: Any) -> None:
    job_id = queue(db)
    store = PostgresJobs(URL, 5.0)
    assert (
        store.get(CourseAccess(MENTOR, CourseLink("moodle45", 6, "DEMO")), job_id)
        is None
    )
    assert (
        store.get(CourseAccess(MENTOR, CourseLink("moodle53", 7, "OTHER")), job_id)
        is None
    )


def test_cancel_does_not_find_a_job_from_another_course_or_site(db: Any) -> None:
    store = PostgresJobs(URL, 5.0)
    for site_id, course_id in (("moodle53", 7), ("moodle45", 6)):
        job_id = queue(db, site_id=site_id, course_id=course_id)
        response = client(store).post(
            f"/api/courses/6/jobs/{job_id}/cancel", headers=change_headers()
        )
        assert response.status_code == 404
        assert response.json()["code"] == "job_not_found"
        assert db.execute(
            "SELECT status FROM grading.job WHERE id = %s", (job_id,)
        ).fetchone() == ("queued",)
        assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone()[0] == 0


def test_cancel_marks_queued_job_and_audits_the_human_action(db: Any) -> None:
    job_id = queue(db)
    response = client(PostgresJobs(URL, 5.0)).post(
        f"/api/courses/6/jobs/{job_id}/cancel", headers=change_headers()
    )
    assert response.status_code == 200
    assert db.execute(
        "SELECT status, finished_at IS NOT NULL FROM grading.job WHERE id = %s",
        (job_id,),
    ).fetchone() == ("cancelled", True)
    assert db.execute(
        "SELECT actor, action, object_ids FROM shared.audit_log"
    ).fetchone() == (
        "mentor-sub-1",
        "job.cancel",
        {"job": str(job_id), "site": "moodle53", "course": 6},
    )


def test_running_job_is_not_cancelled(db: Any) -> None:
    job_id = queue(db)
    db.execute(
        "UPDATE grading.job SET status = 'running', lease_owner = 'fetch@tools-1#ab12', "
        "lease_expires_at = now() + interval '2 minutes' WHERE id = %s",
        (job_id,),
    )
    response = client(PostgresJobs(URL, 5.0)).post(
        f"/api/courses/6/jobs/{job_id}/cancel", headers=change_headers()
    )
    assert response.status_code == 409
    assert db.execute(
        "SELECT status FROM grading.job WHERE id = %s", (job_id,)
    ).fetchone() == ("running",)
    assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone()[0] == 0


def test_audit_failure_rolls_back_job_cancellation(db: Any) -> None:
    job_id = queue(db)
    broken = Principal(ISS, "bad\nsub", "mentor", "6", None)
    response = client(PostgresJobs(URL, 5.0), broken).post(
        f"/api/courses/6/jobs/{job_id}/cancel", headers=change_headers()
    )
    assert response.status_code == 503
    assert db.execute(
        "SELECT status FROM grading.job WHERE id = %s", (job_id,)
    ).fetchone() == ("queued",)
    assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone()[0] == 0


# --- the job list: the status page (UI-04) --------------------------------------------------------


def test_the_job_list_holds_only_this_courses_jobs_newest_first(db: Any) -> None:
    first, second = queue(db), queue(db)
    db.execute(
        "UPDATE grading.job SET created_at = now() - interval '1 hour' WHERE id = %s",
        (first,),
    )
    queue(db, course_id=7)
    queue(db, site_id="moodle45")
    body = client(PostgresJobs(URL, 5.0)).get("/api/courses/6/jobs").json()
    assert [j["job"] for j in body["jobs"]] == [str(second), str(first)]
    assert body["more"] is False
    for job in body["jobs"]:
        assert "payload" not in job and "lease_owner" not in job
        assert "requested_by" not in job and "mentor-sub-1" not in str(job)


def test_the_job_list_filters_by_status_and_says_when_there_are_more(db: Any) -> None:
    jobs = [queue(db) for _ in range(3)]
    db.execute(
        "UPDATE grading.job SET status = 'cancelled', finished_at = now() WHERE id = %s",
        (jobs[0],),
    )
    store = PostgresJobs(URL, 5.0)
    access = CourseAccess(MENTOR, CourseLink("moodle53", 6, "DEMO"))
    cancelled, more = store.recent(access, "cancelled", 50)
    assert [j.id for j in cancelled] == [jobs[0]] and more is False
    two, more = store.recent(access, None, 2)
    assert len(two) == 2 and more is True
    three, more = store.recent(access, None, 3)
    assert len(three) == 3 and more is False


def test_the_job_list_shows_the_version_and_the_workers_heartbeat(db: Any) -> None:
    job_id = queue(db)
    db.execute(
        "UPDATE grading.job SET status = 'running', lease_owner = 'fetch@tools-1#ab12', "
        "lease_expires_at = now() + interval '2 minutes' WHERE id = %s",
        (job_id,),
    )
    db.execute(
        "INSERT INTO grading.worker_heartbeat (worker, host) VALUES ('fetch', 'tools-1')"
    )
    from test_web_review_route_postgres import version

    v = version(db, learner=8101)
    about = JobQueue(db, QueueSettings()).enqueue(
        JobRequest(
            run_id=uuid.uuid4(),
            type="draft",
            site_id="moodle53",
            moodle_course_id=6,
            version_id=v,
            idempotency_key=f"draft:{v}",
        )
    )
    shown = client(PostgresJobs(URL, 5.0)).get("/api/courses/6/jobs").json()["jobs"]
    by_id = {j["job"]: j for j in shown}
    assert by_id[str(job_id)]["worker_last_seen"] is not None
    assert by_id[str(job_id)]["version"] is None
    assert by_id[str(about.id)]["version"] == str(v)


def _running(db: Any, type_: str) -> tuple[uuid.UUID, uuid.UUID]:
    """A job of this course that a worker holds, and its lease token."""
    token, version = uuid.uuid4(), None
    if type_ == "check":
        snapshot = db.execute(
            "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, "
            "assignment_idnumber, table_hash, parsed) VALUES ('moodle53', 6, 'week-2', %s, "
            "'{}'::jsonb) ON CONFLICT (site_id, moodle_course_id, assignment_idnumber, table_hash) "
            "DO UPDATE SET parsed = excluded.parsed RETURNING id",
            ("a" * 64,),
        ).fetchone()[0]
        version = db.execute(
            "INSERT INTO grading.submission_version (site_id, moodle_course_id, "
            "assignment_idnumber, learner_ref, version_key, moodle_snapshot, "
            "marking_table_snapshot_id) VALUES ('moodle53', 6, 'week-2', %s, '0:1', "
            "'{}'::jsonb, %s) RETURNING id",
            (token.int % 1_000_000 + 1, snapshot),
        ).fetchone()[0]
    job_id = db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, status, "
        "max_attempts, lease_owner, lease_expires_at, idempotency_key) VALUES (%s, %s, "
        "'moodle53', 6, %s, 'running', 3, %s, now() + interval '2 minutes', %s) RETURNING id",
        (uuid.uuid4(), type_, version, f"sandbox:{token}", f"{type_}:{uuid.uuid4()}"),
    ).fetchone()[0]
    return uuid.UUID(str(job_id)), token


def _cancel(job_id: uuid.UUID) -> Any:
    return client(PostgresJobs(URL, 5.0)).post(
        f"/api/courses/6/jobs/{job_id}/cancel", headers=change_headers()
    )


def test_a_running_check_job_is_cancelled_and_its_lease_ends(db: Any) -> None:
    job_id, token = _running(db, "check")
    assert _cancel(job_id).status_code == 200
    assert db.execute(
        "SELECT status, lease_owner, lease_expires_at, finished_at IS NOT NULL "
        "FROM grading.job WHERE id = %s",
        (job_id,),
    ).fetchone() == ("cancelled", None, None, True)
    # What the sandbox worker's next heartbeat asks: the job is no longer its own.
    assert db.execute(
        "SELECT grading.sandbox_extend(%s, %s)", (job_id, token)
    ).fetchone() == (False,)
    assert db.execute("SELECT action FROM shared.audit_log").fetchall() == [
        ("job.cancel",)
    ]


@pytest.mark.parametrize("type_", ["fetch", "similarity"])
def test_another_running_job_is_left_alone(db: Any, type_: str) -> None:
    job_id, _ = _running(db, type_)
    response = _cancel(job_id)
    assert response.status_code == 409
    assert response.json()["code"] == "job_not_cancellable"
    assert db.execute(
        "SELECT status FROM grading.job WHERE id = %s", (job_id,)
    ).fetchone() == ("running",)
    assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone()[0] == 0

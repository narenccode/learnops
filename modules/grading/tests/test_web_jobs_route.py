"""Course-scoped job list, progress and queued cancellation (design §6.1; UI-04, OPS-06)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from test_web_course_access import (
    ADMIN,
    BASE,
    COOKIE,
    LINK,
    MENTOR,
    Links,
    Sessions,
    assert_refused,
    change_headers,
)

from gateway_session import SESSION_COOKIE
from lti.gateway.csrf import CSRF_HEADER
from grading import messages
from grading.web.app import create_app, unguarded_routes
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.jobs_route import JobProgress, JobsDown

JOB_ID = uuid.UUID("e181e75b-680e-4c24-a04a-b351ef9a095b")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


class Jobs:
    def __init__(self) -> None:
        self.job: JobProgress | None = JobProgress(
            JOB_ID,
            "fetch",
            "running",
            1,
            5,
            NOW,
            NOW,
            NOW,
            None,
            None,
            NOW,
        )
        self.cancel_result = "cancelled"
        self.down = False
        self.read: list[tuple[CourseAccess, uuid.UUID]] = []
        self.listed: list[tuple[CourseAccess, str | None, int]] = []
        self.more = False
        self.cancelled: list[tuple[CourseAccess, uuid.UUID]] = []

    def get(self, access: CourseAccess, job_id: uuid.UUID) -> JobProgress | None:
        self.read.append((access, job_id))
        if self.down:
            raise JobsDown()
        return self.job if job_id == JOB_ID else None

    def recent(
        self, access: CourseAccess, status: str | None, limit: int
    ) -> tuple[list[JobProgress], bool]:
        self.listed.append((access, status, limit))
        if self.down:
            raise JobsDown()
        return ([] if self.job is None else [self.job]), self.more

    def cancel(self, access: CourseAccess, job_id: uuid.UUID) -> str:
        self.cancelled.append((access, job_id))
        if self.down:
            raise JobsDown()
        return self.cancel_result


def client(
    jobs: Jobs | None,
    *,
    principal: Any = MENTOR,
    links: Links | None = None,
) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links() if links is None else links,
        jobs=jobs,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def test_progress_returns_only_course_job_status_and_worker_heartbeat() -> None:
    jobs = Jobs()
    response = client(jobs).get(f"/api/courses/6/jobs/{JOB_ID}")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "job": str(JOB_ID),
        "type": "fetch",
        "status": "running",
        "version": None,
        "attempts": 1,
        "max_attempts": 5,
        "run_after": NOW.isoformat(),
        "created_at": NOW.isoformat(),
        "started_at": NOW.isoformat(),
        "finished_at": None,
        "error_code": None,
        "worker_last_seen": NOW.isoformat(),
    }
    assert jobs.read == [(CourseAccess(MENTOR, LINK), JOB_ID)]


def test_job_from_another_course_is_not_found() -> None:
    jobs = Jobs()
    response = client(jobs).get(f"/api/courses/7/jobs/{JOB_ID}")
    assert_refused(response, 404, "course_not_found")
    assert jobs.read == []


def test_missing_job_is_course_scoped_404() -> None:
    jobs = Jobs()
    assert_refused(
        client(jobs).get(f"/api/courses/6/jobs/{uuid.uuid4()}"),
        404,
        "job_not_found",
    )


def test_job_progress_is_available_to_a_course_administrator() -> None:
    jobs = Jobs()
    response = client(jobs, principal=ADMIN).get(f"/api/courses/6/jobs/{JOB_ID}")
    assert response.status_code == 200
    assert jobs.read[0][0].principal == ADMIN


def test_job_progress_without_database_is_503() -> None:
    assert_refused(
        client(None).get(f"/api/courses/6/jobs/{JOB_ID}"),
        503,
        "database_not_configured",
    )


def test_job_progress_database_failure_is_503() -> None:
    jobs = Jobs()
    jobs.down = True
    assert_refused(
        client(jobs).get(f"/api/courses/6/jobs/{JOB_ID}"),
        503,
        "database_unavailable",
    )


def test_a_queued_job_can_be_cancelled_and_is_audited_by_the_store() -> None:
    jobs = Jobs()
    response = client(jobs).post(
        f"/api/courses/6/jobs/{JOB_ID}/cancel", headers=change_headers()
    )
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"job": str(JOB_ID), "status": "cancelled"}
    assert jobs.cancelled == [(CourseAccess(MENTOR, LINK), JOB_ID)]


def test_a_job_cannot_be_cancelled_from_another_course() -> None:
    jobs = Jobs()
    response = client(jobs).post(
        f"/api/courses/7/jobs/{JOB_ID}/cancel", headers=change_headers()
    )
    assert_refused(response, 404, "course_not_found")
    assert jobs.cancelled == []


def test_cancel_requires_csrf() -> None:
    jobs = Jobs()
    assert_refused(
        client(jobs).post(f"/api/courses/6/jobs/{JOB_ID}/cancel"),
        403,
        "not_from_the_page",
    )
    assert jobs.cancelled == []


def test_a_job_that_cannot_be_cancelled_is_refused() -> None:
    jobs = Jobs()
    jobs.cancel_result = "not_cancellable"
    response = client(jobs).post(
        f"/api/courses/6/jobs/{JOB_ID}/cancel", headers=change_headers()
    )
    assert_refused(response, 409, "job_not_cancellable")


def test_cancel_database_failure_is_503() -> None:
    jobs = Jobs()
    jobs.down = True
    assert_refused(
        client(jobs).post(
            f"/api/courses/6/jobs/{JOB_ID}/cancel", headers=change_headers()
        ),
        503,
        "database_unavailable",
    )


def test_every_job_route_has_the_required_course_and_csrf_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), jobs=Jobs())
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/api/courses/{course}/jobs" in paths
    assert "/api/courses/{course}/jobs/{job_id}" in paths
    assert "/api/courses/{course}/jobs/{job_id}/cancel" in paths
    assert unguarded_routes(app) == []


def test_job_error_messages_are_present_and_actionable() -> None:
    for code in ("job_not_found", "job_not_cancellable", "bad_job_filter"):
        message, hint = messages.ERRORS[code]
        assert message.endswith(".") and hint.endswith(".")


# --- the job list: the status page (UI-04) --------------------------------------------------------


def test_the_job_list_shows_the_courses_jobs_like_progress_and_whether_there_are_more() -> (
    None
):
    jobs = Jobs()
    jobs.more = True
    response = client(jobs).get("/api/courses/6/jobs")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    progress = client(jobs).get(f"/api/courses/6/jobs/{JOB_ID}").json()
    assert response.json() == {"jobs": [progress], "more": True}
    assert jobs.listed == [(CourseAccess(MENTOR, LINK), None, 50)]


def test_the_job_list_can_be_filtered_by_status_and_sized() -> None:
    jobs = Jobs()
    web = client(jobs)
    assert web.get("/api/courses/6/jobs?status=queued&limit=200").status_code == 200
    assert web.get("/api/courses/6/jobs?limit=1").status_code == 200
    assert [(s, n) for _, s, n in jobs.listed] == [("queued", 200), (None, 1)]


def test_a_bad_job_filter_is_refused_without_repeating_it() -> None:
    jobs = Jobs()
    web = client(jobs)
    for query in (
        "status=SECRET",
        "status=",
        "limit=0",
        "limit=201",
        "limit=SECRET",
        "limit=٣",
    ):
        response = web.get(f"/api/courses/6/jobs?{query}")
        assert_refused(response, 400, "bad_job_filter")
        assert "SECRET" not in response.text
    assert jobs.listed == []


def test_the_job_list_is_course_scoped_and_needs_a_database() -> None:
    jobs = Jobs()
    assert_refused(client(jobs).get("/api/courses/7/jobs"), 404, "course_not_found")
    assert jobs.listed == []
    assert_refused(
        client(None).get("/api/courses/6/jobs"), 503, "database_not_configured"
    )
    jobs.down = True
    assert_refused(client(jobs).get("/api/courses/6/jobs"), 503, "database_unavailable")


def test_the_session_answers_the_token_a_change_needs() -> None:
    # G1: the page reads csrf_token from /api/session and sends it back on every change.
    jobs = Jobs()
    web = client(jobs)
    token = web.get("/api/session").json()["csrf_token"]
    url = f"/api/courses/6/jobs/{JOB_ID}/cancel"
    assert (
        web.post(url, headers={CSRF_HEADER: token, "Origin": BASE}).status_code == 200
    )
    wrong = web.post(url, headers={CSRF_HEADER: "0" * 64, "Origin": BASE})
    assert_refused(wrong, 403, "not_from_the_page")

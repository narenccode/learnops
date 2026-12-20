"""POST /api/courses/{course}/write without a database (FR-G-06; design §6.1; PRD SEC-02, SEC-09,
OPS-06, UI-05).

The session, the course link and the queue are fakes; the course checks are the real ones of #411.
Test data only.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import (
    ADMIN,
    BASE,
    COOKIE,
    ISS,
    LINK,
    MENTOR,
    Links,
    Sessions,
    assert_refused,
    change_headers,
)

from gateway_session import SESSION_COOKIE, Principal
from grading.web.app import create_app, unguarded_routes
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.write_route import WriteRun, WritesDown, audit_entry


class Writes:
    def __init__(self, run: WriteRun | None = None) -> None:
        self.run = run or WriteRun(uuid.uuid4())
        self.asked: list[CourseAccess] = []
        self.down = False

    def queue(self, access: CourseAccess) -> WriteRun:
        self.asked.append(access)
        if self.down:
            raise WritesDown()
        return self.run


def client(principal: Principal = MENTOR, writes: Writes | None = None) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links(),
        writes=writes,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def post(web: TestClient, course: str = "6", **headers: str) -> Any:
    return web.post(f"/api/courses/{course}/write", headers=change_headers(**headers))


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_the_answer_says_what_was_queued_and_why_the_rest_was_not(
    principal: Principal,
) -> None:
    job = uuid.uuid4()
    run = WriteRun(uuid.uuid4(), [job], waiting=2, done=1, refused={"version_stale": 1})
    writes = Writes(run)
    response = post(client(principal, writes))
    assert response.status_code == 202
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "run": str(run.run_id),
        "queued": 1,
        "jobs": [str(job)],
        "waiting": 2,
        "already_queued": 1,
        "refused": {"version_stale": 1},
    }
    (access,) = writes.asked
    # The site and course come from shared.course_link, never from the request.
    assert access.course == LINK and access.principal == principal


def test_another_course_is_not_found_and_nothing_is_queued() -> None:
    writes = Writes()
    assert_refused(post(client(writes=writes), course="7"), 404, "course_not_found")
    assert writes.asked == []


@pytest.mark.parametrize(
    "headers",
    [{"X-LearnOps-CSRF": ""}, {"Origin": "https://evil.invalid"}],
    ids=["no token", "another site"],
)
def test_a_write_not_from_the_tools_page_is_refused(headers: dict[str, str]) -> None:
    writes = Writes()
    assert_refused(post(client(writes=writes), **headers), 403, "not_from_the_page")
    assert writes.asked == []


def test_reading_is_not_a_write() -> None:
    assert client(writes=Writes()).get("/api/courses/6/write").status_code == 405


def test_without_a_database_a_write_is_a_503() -> None:
    assert_refused(post(client(writes=None)), 503, "database_not_configured")


def test_a_database_that_does_not_answer_is_a_503() -> None:
    writes = Writes()
    writes.down = True
    assert_refused(post(client(writes=writes)), 503, "database_unavailable")


def test_the_route_has_both_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), writes=Writes())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/write" in paths
    assert unguarded_routes(app) == []


def test_the_audit_entry_holds_who_where_and_counts_only() -> None:
    run = WriteRun(uuid.uuid4(), [uuid.uuid4(), uuid.uuid4()], waiting=3)
    entry = audit_entry(CourseAccess(MENTOR, LINK), run)
    assert (entry.module, entry.actor, entry.action) == (
        "grading",
        "mentor-sub-1",
        "write.queue",
    )
    assert (entry.iss, entry.lti_context_id) == (ISS, "6")
    assert dict(entry.object_ids) == {
        "run": str(run.run_id),
        "site": "moodle53",
        "course": 6,
        "jobs": 2,
    }

"""POST /api/courses/{course}/submissions/{version}/redraft without a database (FR-G-03, FR-G-05;
design §6.1, §6.4; PRD SEC-02, SEC-09, OPS-06, UI-05).

The session, the course link and the store are fakes; the course checks are the real ones of #411.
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
from grading.web.redraft_route import Redrafted, RedraftsDown, audit_entry

VERSION = uuid.UUID("3b2e4f60-1c7d-4a8e-9f12-6d5c4b3a2f10")
JOB = uuid.UUID("5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a")
RUN = uuid.UUID("9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b")
OLD = uuid.UUID("1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d")


class Store:
    def __init__(self, outcome: Any = None) -> None:
        self.outcome = (
            outcome if outcome is not None else Redrafted(VERSION, JOB, RUN, OLD)
        )
        self.asked: list[tuple[CourseAccess, uuid.UUID]] = []
        self.down = False

    def redraft(self, access: CourseAccess, version_id: uuid.UUID) -> Any:
        self.asked.append((access, version_id))
        if self.down:
            raise RedraftsDown()
        return self.outcome


def client(principal: Principal = MENTOR, store: Store | None = None) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links(),
        redrafts=store,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def post(
    web: TestClient, version: str = str(VERSION), course: str = "6", **headers: str
) -> Any:
    return web.post(
        f"/api/courses/{course}/submissions/{version}/redraft",
        headers=change_headers(**headers),
    )


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_a_redraft_is_accepted_and_names_its_job(principal: Principal) -> None:
    store = Store()
    response = post(client(principal, store))
    assert response.status_code == 202
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "version": str(VERSION),
        "job": str(JOB),
        "check_run": str(RUN),
    }
    # The site and course come from shared.course_link, never from the request.
    assert store.asked == [(CourseAccess(principal, LINK), VERSION)]


@pytest.mark.parametrize(
    ("outcome", "status", "code"),
    [
        ("not_found", 404, "submission_not_found"),
        ("not_redraftable", 409, "redraft_not_allowed"),
    ],
)
def test_a_refused_redraft_says_why(outcome: str, status: int, code: str) -> None:
    assert_refused(post(client(store=Store(outcome))), status, code)


@pytest.mark.parametrize("version", ["1", "not-a-uuid"])
def test_a_version_id_that_cannot_exist_is_not_found(version: str) -> None:
    store = Store()
    assert_refused(
        post(client(store=store), version=version), 404, "submission_not_found"
    )
    assert store.asked == []


@pytest.mark.parametrize(
    "headers",
    [{"X-LearnOps-CSRF": ""}, {"Origin": "https://evil.invalid"}],
    ids=["no token", "another site"],
)
def test_a_redraft_not_from_the_tools_page_is_refused(headers: dict[str, str]) -> None:
    store = Store()
    assert_refused(post(client(store=store), **headers), 403, "not_from_the_page")
    assert store.asked == []


def test_another_course_is_not_found_and_nothing_is_queued() -> None:
    store = Store()
    assert_refused(post(client(store=store), course="7"), 404, "course_not_found")
    assert store.asked == []


def test_without_a_database_it_is_a_503() -> None:
    assert_refused(post(client(store=None)), 503, "database_not_configured")


def test_a_database_that_does_not_answer_is_a_503() -> None:
    store = Store()
    store.down = True
    assert_refused(post(client(store=store)), 503, "database_unavailable")


def test_the_route_has_both_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), redrafts=Store())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/submissions/{version}/redraft" in paths
    assert unguarded_routes(app) == []


def test_the_audit_entry_holds_ids_only() -> None:
    entry = audit_entry(CourseAccess(MENTOR, LINK), Redrafted(VERSION, JOB, RUN, OLD))
    assert (entry.module, entry.actor, entry.action) == (
        "grading",
        "mentor-sub-1",
        "redraft",
    )
    assert (entry.iss, entry.lti_context_id) == (ISS, "6")
    assert dict(entry.object_ids) == {
        "version": str(VERSION),
        "site": "moodle53",
        "course": 6,
        "job": str(JOB),
        "check_run": str(RUN),
        "discarded": str(OLD),
    }
    first = audit_entry(CourseAccess(MENTOR, LINK), Redrafted(VERSION, JOB, RUN, None))
    assert "discarded" not in dict(first.object_ids)

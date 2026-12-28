"""POST /api/courses/{course}/flags/{flag}/acknowledge without a database (FR-G-04; design §3.1,
§6.1; PRD C3.11, SEC-02, SEC-09, OPS-06, UI-05).

The session, the course link and the store are fakes; the course checks are the real ones of #411.
Test data only.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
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
from grading.web.flag_route import Acknowledged, FlagsDown, audit_entry

FLAG = uuid.UUID("7a1c0d52-3b5e-4c1f-9d61-2f0c8e4b9a10")
AT = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)


class Store:
    def __init__(self, outcome: Any = None) -> None:
        self.outcome = outcome if outcome is not None else Acknowledged(FLAG, AT)
        self.asked: list[tuple[CourseAccess, uuid.UUID]] = []
        self.down = False

    def acknowledge(self, access: CourseAccess, flag_id: uuid.UUID) -> Any:
        self.asked.append((access, flag_id))
        if self.down:
            raise FlagsDown()
        return self.outcome


def client(principal: Principal = MENTOR, store: Store | None = None) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links(),
        flags=store,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def post(
    web: TestClient, flag: str = str(FLAG), course: str = "6", **headers: str
) -> Any:
    return web.post(
        f"/api/courses/{course}/flags/{flag}/acknowledge",
        headers=change_headers(**headers),
    )


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_an_acknowledgement_says_which_flag_and_when(principal: Principal) -> None:
    store = Store()
    response = post(client(principal, store))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "flag": str(FLAG),
        "acknowledged_at": "2026-12-20T10:00:00+00:00",
    }
    # The site and course come from shared.course_link, never from the request.
    assert store.asked == [(CourseAccess(principal, LINK), FLAG)]


@pytest.mark.parametrize(
    ("outcome", "status", "code"),
    [
        ("not_found", 404, "flag_not_found"),
        ("already_acknowledged", 409, "flag_already_acknowledged"),
    ],
)
def test_a_refused_acknowledgement_says_why(
    outcome: str, status: int, code: str
) -> None:
    assert_refused(post(client(store=Store(outcome))), status, code)


@pytest.mark.parametrize("flag", ["1", "not-a-uuid", "7a1c0d52"])
def test_a_flag_id_that_cannot_exist_is_not_found(flag: str) -> None:
    store = Store()
    assert_refused(post(client(store=store), flag=flag), 404, "flag_not_found")
    assert store.asked == []


@pytest.mark.parametrize(
    "headers",
    [{"X-LearnOps-CSRF": ""}, {"Origin": "https://evil.invalid"}],
    ids=["no token", "another site"],
)
def test_an_acknowledgement_not_from_the_tools_page_is_refused(
    headers: dict[str, str],
) -> None:
    store = Store()
    assert_refused(post(client(store=store), **headers), 403, "not_from_the_page")
    assert store.asked == []


def test_another_course_is_not_found_and_nothing_is_acknowledged() -> None:
    store = Store()
    assert_refused(post(client(store=store), course="7"), 404, "course_not_found")
    assert store.asked == []


def test_reading_is_not_an_acknowledgement() -> None:
    web = client(store=Store())
    assert web.get(f"/api/courses/6/flags/{FLAG}/acknowledge").status_code == 405


def test_without_a_database_it_is_a_503() -> None:
    assert_refused(post(client(store=None)), 503, "database_not_configured")


def test_a_database_that_does_not_answer_is_a_503() -> None:
    store = Store()
    store.down = True
    assert_refused(post(client(store=store)), 503, "database_unavailable")


def test_the_route_has_both_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), flags=Store())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/flags/{flag}/acknowledge" in paths
    assert unguarded_routes(app) == []


def test_the_audit_entry_holds_who_where_and_the_flag_only() -> None:
    entry = audit_entry(CourseAccess(MENTOR, LINK), FLAG)
    assert (entry.module, entry.actor, entry.action) == (
        "grading",
        "mentor-sub-1",
        "flag.acknowledge",
    )
    assert (entry.iss, entry.lti_context_id) == (ISS, "6")
    assert dict(entry.object_ids) == {
        "flag": str(FLAG),
        "site": "moodle53",
        "course": 6,
    }

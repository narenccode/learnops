"""POST /api/courses/{course}/fetch without a database (FR-G-01; design §6.1, §6.4; PRD SEC-02,
SEC-09, OPS-06, UI-05).

The session, the course link and the queue are fakes; the course checks are the real ones of #411.
Test data only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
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
from grading.web.config import ConfigError, WebSettings
from grading.web.course_access import CourseAccess
from grading.web.fetch_route import FetchesDown, Queued, audit_entry

NOON = datetime(2026, 12, 15, 12, 5, tzinfo=UTC)


class Fetches:
    """A fake queue keyed like the real one: the same key returns the same job."""

    def __init__(self) -> None:
        self.jobs: dict[str, uuid.UUID] = {}
        self.asked: list[tuple[CourseAccess, str]] = []
        self.down = False

    def queue(self, access: CourseAccess, key: str) -> Queued:
        self.asked.append((access, key))
        if self.down:
            raise FetchesDown()
        new = key not in self.jobs
        job = self.jobs.setdefault(key, uuid.uuid4())
        return Queued(job, "queued", new)


def client(
    principal: Principal = MENTOR,
    fetches: Fetches | None = None,
    links: Links | None = None,
    settings: WebSettings | None = None,
) -> TestClient:
    app = create_app(
        settings or WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=links or Links(),
        fetches=fetches,
        now=lambda: NOON,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def post(web: TestClient, course: str = "6", **headers: str) -> Any:
    return web.post(f"/api/courses/{course}/fetch", headers=change_headers(**headers))


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_a_fetch_is_queued_for_the_course_of_the_link(principal: Principal) -> None:
    fetches = Fetches()
    response = post(client(principal, fetches))
    assert response.status_code == 202
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert body["status"] == "queued" and body["new"] is True
    ((access, key),) = fetches.asked
    # The site and course come from shared.course_link, never from the request.
    assert access.course == LINK and access.principal == principal
    assert key == "fetch:moodle53:6:2026121512"


def test_a_second_click_in_the_same_hour_gets_the_same_job() -> None:
    fetches = Fetches()
    web = client(fetches=fetches)
    first, second = post(web).json(), post(web).json()
    assert first["job"] == second["job"]
    assert (first["new"], second["new"]) == (True, False)


def test_another_course_is_not_found_and_nothing_is_queued() -> None:
    fetches = Fetches()
    assert_refused(post(client(fetches=fetches), course="7"), 404, "course_not_found")
    assert fetches.asked == []


@pytest.mark.parametrize(
    "headers",
    [{"X-LearnOps-CSRF": ""}, {"Origin": "https://evil.invalid"}],
    ids=["no token", "another site"],
)
def test_a_fetch_not_from_the_tools_page_is_refused(headers: dict[str, str]) -> None:
    fetches = Fetches()
    assert_refused(post(client(fetches=fetches), **headers), 403, "not_from_the_page")
    assert fetches.asked == []


def test_reading_is_not_a_fetch() -> None:
    assert client(fetches=Fetches()).get("/api/courses/6/fetch").status_code == 405


def test_without_a_database_a_fetch_is_a_503() -> None:
    assert_refused(post(client(fetches=None)), 503, "database_not_configured")


def test_a_database_that_does_not_answer_is_a_503() -> None:
    fetches = Fetches()
    fetches.down = True
    assert_refused(post(client(fetches=fetches)), 503, "database_unavailable")


def test_the_route_has_both_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), fetches=Fetches())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/fetch" in paths
    assert unguarded_routes(app) == []


def test_the_audit_entry_holds_who_where_and_ids_only() -> None:
    job = uuid.uuid4()
    entry = audit_entry(CourseAccess(MENTOR, LINK), job, new=False)
    assert (entry.module, entry.actor, entry.action) == (
        "grading",
        "mentor-sub-1",
        "fetch",
    )
    assert (entry.iss, entry.lti_context_id) == (ISS, "6")
    assert dict(entry.object_ids) == {
        "job": str(job),
        "site": "moodle53",
        "course": 6,
        "new": 0,
    }


def test_a_bad_queue_setting_stops_the_service_with_its_name() -> None:
    with pytest.raises(ConfigError, match="GRADING_JOB_MAX_ATTEMPTS"):
        WebSettings.from_env({"GRADING_JOB_MAX_ATTEMPTS": "0"})

"""POST /api/courses/{course}/write-attempts/{attempt}/retry without a database (FR-G-06; design
§6.1, §10.1; PRD C3.8, SEC-02, SEC-09, OPS-06, UI-05).

The session, the course link and the retries are fakes; the course checks are the real ones. Test data
only.
"""

from __future__ import annotations

import threading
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
from grading.jobs import write_job
from grading.jobs.queue import Job
from grading.jobs.runner import Failed, JobContext
from grading.jobs.write_job import attempt_key, base_key
from grading.web.app import create_app, unguarded_routes
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.retry_route import REFUSALS, Retried, RetriesDown, audit_entry

ATTEMPT = uuid.uuid4()


class Retries:
    def __init__(self, outcome: Retried | str | None = None) -> None:
        self.outcome = outcome or Retried(ATTEMPT, uuid.uuid4(), 1)
        self.asked: list[tuple[CourseAccess, uuid.UUID]] = []
        self.down = False

    def retry(self, access: CourseAccess, attempt_id: uuid.UUID) -> Any:
        self.asked.append((access, attempt_id))
        if self.down:
            raise RetriesDown()
        return self.outcome


def client(principal: Principal = MENTOR, retries: Retries | None = None) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links(),
        retries=retries,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def post(
    web: TestClient, attempt: str = str(ATTEMPT), course: str = "6", **headers: str
) -> Any:
    return web.post(
        f"/api/courses/{course}/write-attempts/{attempt}/retry",
        headers=change_headers(**headers),
    )


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_a_retry_answers_with_the_new_job(principal: Principal) -> None:
    retries = Retries()
    response = post(client(principal, retries))
    assert response.status_code == 202
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "attempt": str(ATTEMPT),
        "job": str(retries.outcome.job_id),  # type: ignore[union-attr]
        "retry": 1,
    }
    ((access, attempt),) = retries.asked
    assert access.course == LINK and attempt == ATTEMPT


@pytest.mark.parametrize("refusal", sorted(REFUSALS))
def test_each_refusal_has_its_status_and_message(refusal: str) -> None:
    status, code = REFUSALS[refusal]
    assert_refused(post(client(retries=Retries(refusal))), status, code)


def test_a_malformed_attempt_id_is_not_found_and_nothing_is_asked() -> None:
    retries = Retries()
    assert_refused(
        post(client(retries=retries), attempt="1"), 404, "write_attempt_not_found"
    )
    assert retries.asked == []


def test_another_course_is_not_found() -> None:
    retries = Retries()
    assert_refused(post(client(retries=retries), course="7"), 404, "course_not_found")
    assert retries.asked == []


def test_a_retry_not_from_the_tools_page_is_refused() -> None:
    retries = Retries()
    response = post(client(retries=retries), **{"X-LearnOps-CSRF": ""})
    assert_refused(response, 403, "not_from_the_page")
    assert retries.asked == []


def test_without_a_database_or_with_one_down_it_is_a_503() -> None:
    assert_refused(post(client(retries=None)), 503, "database_not_configured")
    down = Retries()
    down.down = True
    assert_refused(post(client(retries=down)), 503, "database_unavailable")


def test_the_route_has_both_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), retries=Retries())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/write-attempts/{attempt}/retry" in paths
    assert unguarded_routes(app) == []


def test_the_audit_entry_holds_ids_only() -> None:
    job = uuid.uuid4()
    entry = audit_entry(CourseAccess(MENTOR, LINK), Retried(ATTEMPT, job, 2))
    assert (entry.actor, entry.action, entry.iss, entry.lti_context_id) == (
        "mentor-sub-1",
        "write.retry",
        ISS,
        "6",
    )
    assert dict(entry.object_ids) == {
        "attempt": str(ATTEMPT),
        "job": str(job),
        "retry": 2,
        "site": "moodle53",
        "course": 6,
    }


def test_a_retry_key_is_the_approval_key_plus_its_number() -> None:
    base = f"write:{uuid.uuid4()}:{'a' * 32}"
    assert attempt_key(base, 0) == base
    assert attempt_key(base, 3) == f"{base}:r3"
    assert base_key(attempt_key(base, 3)) == base_key(base) == base


@pytest.mark.parametrize("retry", [-1, "1", True, 1.0])
def test_the_handler_refuses_a_bad_retry_number_before_anything(retry: Any) -> None:
    job = Job(uuid.uuid4(), uuid.uuid4(), "write", "moodle53", 6, uuid.uuid4(),
              {"retry": retry}, "running", 1, 1, "w", None)  # fmt: skip
    handler = write_job.write_handler(
        lambda: pytest.fail("no database is opened"),
        lambda: pytest.fail("no Moodle transport is made"),
        {},
    )
    with pytest.raises(Failed) as raised:
        handler(JobContext(job, threading.Event()))
    assert raised.value.code == "bad_payload"

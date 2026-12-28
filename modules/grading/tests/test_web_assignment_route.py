"""The assignment list and the mentor's confirmation, without a database (FR-G-01; design §4.1,
§6.1; Q71; PRD SEC-02, SEC-09, OPS-06, UI-05).

The session, the course link and the store are fakes; the course checks are the real ones of #411.
Test data only.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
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
from grading.web.assignment_route import (
    IDNUMBER,
    AssignmentsDown,
    CourseAssignment,
    audit_entry,
)
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess

ROOT = Path(__file__).resolve().parents[3]
SEEN = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
CONFIRMED = datetime(2026, 12, 20, 9, 5, tzinfo=timezone.utc)
LIST = [
    CourseAssignment(
        84, "Week 2 project", "to_grade", 10, 2, SEEN, "week-2-project", CONFIRMED
    ),
    CourseAssignment(85, "Week 3 project", "to_grade", 10, 3, SEEN, None, None),
    CourseAssignment(86, "Team task", "team_submission", 20, None, SEEN, None, None),
]


class Store:
    def __init__(self, outcome: str = "confirmed") -> None:
        self.outcome = outcome
        self.asked: list[tuple[Any, ...]] = []
        self.down = False

    def list(self, access: CourseAccess) -> list[CourseAssignment]:
        self.asked.append(("list", access))
        if self.down:
            raise AssignmentsDown()
        return LIST

    def confirm(self, access: CourseAccess, cmid: int, idnumber: str) -> Any:
        self.asked.append(("confirm", access, cmid, idnumber))
        if self.down:
            raise AssignmentsDown()
        return self.outcome


def client(principal: Principal = MENTOR, store: Store | None = None) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links(),
        assignments=store,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def confirm(
    web: TestClient,
    cmid: str = "85",
    body: Any = None,
    course: str = "6",
    **headers: str,
) -> Any:
    raw = json.dumps({"b1_idnumber": "week-3-project"} if body is None else body)
    return web.post(
        f"/api/courses/{course}/assignments/{cmid}/confirm",
        content=raw,
        headers=change_headers(**headers) | {"Content-Type": "application/json"},
    )


# --- the list ------------------------------------------------------------------------------------


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_the_list_shows_each_assignment_and_its_confirmed_match(
    principal: Principal,
) -> None:
    store = Store()
    response = client(principal, store).get("/api/courses/6/assignments")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    first, second, third = response.json()["assignments"]
    assert first == {
        "cmid": 84,
        "name": "Week 2 project",
        "status": "to_grade",
        "max_grade": 10,
        "criteria": 2,
        "seen_at": "2026-12-20T09:00:00+00:00",
        "confirmed": {
            "b1_idnumber": "week-2-project",
            "confirmed_at": "2026-12-20T09:05:00+00:00",
        },
    }
    assert second["confirmed"] is None
    assert (third["status"], third["criteria"]) == ("team_submission", None)
    # Who confirmed (an LTI sub) is never in the answer.
    assert "mentor-sub" not in response.text and "confirmed_by" not in response.text
    # The site and course come from shared.course_link, never from the request.
    assert store.asked == [("list", CourseAccess(principal, LINK))]


def test_another_courses_list_is_not_found() -> None:
    store = Store()
    assert_refused(
        client(store=store).get("/api/courses/7/assignments"), 404, "course_not_found"
    )
    assert store.asked == []


# --- the confirmation ----------------------------------------------------------------------------


def test_a_confirmation_is_stored_for_the_mentor_of_the_course() -> None:
    store = Store()
    response = confirm(client(store=store))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "cmid": 85,
        "b1_idnumber": "week-3-project",
        "status": "confirmed",
    }
    assert store.asked == [
        ("confirm", CourseAccess(MENTOR, LINK), 85, "week-3-project")
    ]


@pytest.mark.parametrize(
    ("outcome", "status", "code"),
    [
        ("not_found", 404, "assignment_not_found"),
        ("already_confirmed", 409, "assignment_already_confirmed"),
        ("idnumber_taken", 409, "idnumber_already_confirmed"),
    ],
)
def test_a_refused_confirmation_says_why(outcome: str, status: int, code: str) -> None:
    assert_refused(confirm(client(store=Store(outcome))), status, code)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"b1_idnumber": ""},
        {"b1_idnumber": 85},
        {"b1_idnumber": "Week-3"},
        {"b1_idnumber": "week--3"},
        {"b1_idnumber": "week-3\n"},
        {"b1_idnumber": "a" * 101},
        ["week-3"],
        "x" * 2000,
    ],
    ids=[
        "missing",
        "empty",
        "number",
        "upper",
        "double hyphen",
        "newline",
        "long",
        "list",
        "big",
    ],
)
def test_a_bad_idnumber_is_refused_and_not_repeated(body: Any) -> None:
    store = Store()
    response = confirm(client(store=store), body=body)
    assert_refused(response, 400, "bad_idnumber")
    assert store.asked == []


def test_a_body_that_is_not_json_is_refused() -> None:
    store = Store()
    response = client(store=store).post(
        "/api/courses/6/assignments/85/confirm",
        content=b"\xff{",
        headers=change_headers(),
    )
    assert_refused(response, 400, "bad_idnumber")
    assert store.asked == []


@pytest.mark.parametrize("cmid", ["0", "-1", "abc", "1" * 20])
def test_a_cmid_that_cannot_exist_is_not_found(cmid: str) -> None:
    store = Store()
    assert_refused(confirm(client(store=store), cmid=cmid), 404, "assignment_not_found")
    assert store.asked == []


@pytest.mark.parametrize(
    "headers",
    [{"X-LearnOps-CSRF": ""}, {"Origin": "https://evil.invalid"}],
    ids=["no token", "another site"],
)
def test_a_confirmation_not_from_the_tools_page_is_refused(
    headers: dict[str, str],
) -> None:
    store = Store()
    assert_refused(confirm(client(store=store), **headers), 403, "not_from_the_page")
    assert store.asked == []


def test_another_course_is_not_found_and_nothing_is_confirmed() -> None:
    store = Store()
    assert_refused(confirm(client(store=store), course="7"), 404, "course_not_found")
    assert store.asked == []


# --- no database, and the guards -----------------------------------------------------------------


def test_without_a_database_both_routes_are_a_503() -> None:
    web = client(store=None)
    assert_refused(
        web.get("/api/courses/6/assignments"), 503, "database_not_configured"
    )
    assert_refused(confirm(web), 503, "database_not_configured")


def test_a_database_that_does_not_answer_is_a_503() -> None:
    store = Store()
    store.down = True
    web = client(store=store)
    assert_refused(web.get("/api/courses/6/assignments"), 503, "database_unavailable")
    assert_refused(confirm(web), 503, "database_unavailable")


def test_both_routes_have_their_checks() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), assignments=Store())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/assignments" in paths
    assert "/api/courses/{course}/assignments/{cmid}/confirm" in paths
    assert unguarded_routes(app) == []


def test_the_audit_entry_holds_who_where_and_the_pair_only() -> None:
    entry = audit_entry(CourseAccess(MENTOR, LINK), 85, "week-3-project")
    assert (entry.module, entry.actor, entry.action) == (
        "grading",
        "mentor-sub-1",
        "assignment.confirm",
    )
    assert (entry.iss, entry.lti_context_id) == (ISS, "6")
    assert dict(entry.object_ids) == {
        "site": "moodle53",
        "course": 6,
        "cmid": 85,
        "b1_idnumber": "week-3-project",
    }


def test_the_idnumber_form_is_the_contracts_identifier() -> None:
    schema = json.loads(
        (ROOT / "contracts" / "course-package.v1.schema.json").read_text(
            encoding="utf-8"
        )
    )
    pattern = schema["$defs"]["identifier"]["pattern"]
    # The schema anchors its end with (?![\s\S]); fullmatch does the same here.
    assert pattern == "^" + IDNUMBER.pattern + r"(?![\s\S])"

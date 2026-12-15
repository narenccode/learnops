"""The grading web service, part 2 (design §6.1, §13 row 14; PRD SEC-02, SEC-09, EXT-07, UI-05):
course access, the CSRF check, and the rule that every route outside /health and /api/session is
a course route with both checks.

No database: a fake session source and a fake `shared.course_link`. No real course routes exist
yet, so each test attaches its own GET and POST route to the app. Test data only.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from grading import messages
from grading.web.app import create_app, unguarded_routes
from grading.web.config import ConfigError, WebSettings
from grading.web.course_access import CourseAccess, CourseLink, LinksDown
from lti.gateway.csrf import CSRF_HEADER, csrf_token

ISS = "https://moodle53.lab.invalid"
OTHER_ISS = "https://moodle45.lab.invalid"
BASE = "https://gateway.lab.invalid"
COOKIE = "cookie-value_1"
MENTOR = Principal(ISS, "mentor-sub-1", "mentor", "6", "Demo course")
ADMIN = Principal(ISS, "admin-sub-1", "administrator", "6", "Demo course")
LINK = CourseLink("moodle53", 6, "DEMO")


class Sessions:
    def __init__(self, principal: Principal) -> None:
        self.principal = principal

    def session(self, cookie: str) -> Principal:
        return self.principal


class Links:
    """A fake `shared.course_link`, keyed like the table: issuer plus context id."""

    def __init__(self, rows: dict[tuple[str, str], CourseLink] | None = None) -> None:
        self.rows = {(ISS, "6"): LINK} if rows is None else rows
        self.asked: list[tuple[str, str]] = []
        self.down = False

    def find(self, iss: str, context_id: str) -> CourseLink | None:
        self.asked.append((iss, context_id))
        if self.down:
            raise LinksDown()
        return self.rows.get((iss, context_id))


def build(
    principal: Principal = MENTOR,
    links: Links | None = None,
    settings: WebSettings | None = None,
) -> FastAPI:
    """The app with one course GET and one course POST, guarded as real course routes will be."""
    app = create_app(
        settings or WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links() if links is None else links,
    )
    access, csrf = app.state.require_course_access, app.state.require_csrf

    @app.get("/api/courses/{course}/probe")
    def probe(checked: CourseAccess = Depends(access)) -> dict[str, Any]:
        return {
            "site": checked.course.site_id,
            "course": checked.course.moodle_course_id,
        }

    @app.post("/api/courses/{course}/probe", dependencies=[Depends(csrf)])
    def change(checked: CourseAccess = Depends(access)) -> dict[str, str]:
        return {"changed": "yes"}

    return app


def client(app: FastAPI) -> TestClient:
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def change_headers(**overrides: str) -> dict[str, str]:
    headers = {CSRF_HEADER: csrf_token(COOKIE), "Origin": BASE}
    headers.update(overrides)
    return {k: v for k, v in headers.items() if v}


def assert_refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    message, hint = messages.ERRORS[code]
    assert response.json() == {"code": code, "message": message, "hint": hint}


# --- course access (SEC-02; design §6.1; Q35) ---------------------------------------------------


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_the_launched_course_is_reached_with_its_site(principal: Principal) -> None:
    links = Links()
    response = client(build(principal, links)).get("/api/courses/6/probe")
    assert response.status_code == 200
    assert response.json() == {"site": "moodle53", "course": 6}
    assert links.asked == [(ISS, "6")]  # issuer plus context id, never the id alone


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
@pytest.mark.parametrize("course", ["7", "06", "6a", "0", "-6", "1" * 20])
def test_any_other_course_is_not_found_before_the_table_is_read(
    principal: Principal, course: str
) -> None:
    # Q35: an administrator also reaches a course only through a launch from it.
    links = Links({(ISS, "6"): LINK, (ISS, "7"): CourseLink("moodle53", 7, "OTHER")})
    response = client(build(principal, links)).get(f"/api/courses/{course}/probe")
    assert_refused(response, 404, "course_not_found")
    assert links.asked == []


def test_an_unlinked_course_is_refused_with_what_to_do() -> None:
    response = client(build(links=Links({}))).get("/api/courses/6/probe")
    assert_refused(response, 403, "course_not_linked")


def test_the_same_course_number_on_another_site_is_not_this_course() -> None:
    # Course 6 is linked for the other site only: a launch from this site must not reach it.
    links = Links({(OTHER_ISS, "6"): CourseLink("moodle45", 6, "DEMO45")})
    response = client(build(links=links)).get("/api/courses/6/probe")
    assert_refused(response, 403, "course_not_linked")
    assert links.asked == [(ISS, "6")]


def test_a_link_for_another_course_number_is_never_used() -> None:
    # The table's check makes this impossible; the second check still refuses it.
    links = Links({(ISS, "6"): CourseLink("moodle53", 9, "WRONG")})
    response = client(build(links=links)).get("/api/courses/6/probe")
    assert_refused(response, 404, "course_not_found")


def test_a_learner_never_reaches_a_course() -> None:
    learner = Principal(ISS, "learner-sub-1", "learner", "6", None)
    links = Links()
    response = client(build(learner, links)).get("/api/courses/6/probe")
    assert_refused(response, 403, "not_allowed")
    assert links.asked == []


def test_without_a_database_a_course_route_is_a_503() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), sessions=Sessions(MENTOR))
    access = app.state.require_course_access

    @app.get("/api/courses/{course}/probe")
    def probe(checked: CourseAccess = Depends(access)) -> dict[str, str]:
        return {}

    assert_refused(
        client(app).get("/api/courses/6/probe"), 503, "database_not_configured"
    )


def test_a_database_that_does_not_answer_is_a_503() -> None:
    links = Links()
    links.down = True
    response = client(build(links=links)).get("/api/courses/6/probe")
    assert_refused(response, 503, "database_unavailable")


def test_no_session_is_refused_before_the_course_is_looked_at() -> None:
    links = Links()
    response = TestClient(build(links=links)).get("/api/courses/6/probe")
    assert_refused(response, 401, "session_ended")
    assert links.asked == []


# --- CSRF (SEC-09) ------------------------------------------------------------------------------


def test_a_change_from_our_own_page_is_accepted() -> None:
    response = client(build()).post("/api/courses/6/probe", headers=change_headers())
    assert response.status_code == 200 and response.json() == {"changed": "yes"}


@pytest.mark.parametrize(
    "headers",
    [
        change_headers(**{CSRF_HEADER: ""}),
        change_headers(**{CSRF_HEADER: csrf_token("another-session")}),
        change_headers(
            **{CSRF_HEADER: COOKIE}
        ),  # the session cookie itself is not the token
        change_headers(Origin=""),
        change_headers(Origin="https://evil.invalid"),
        change_headers(
            Origin="http://gateway.lab.invalid"
        ),  # another scheme is another site
        change_headers(Origin="https://gateway.lab.invalid:8443"),
    ],
    ids=[
        "no token",
        "another session's token",
        "the cookie",
        "no origin",
        "another site",
        "http",
        "another port",
    ],
)
def test_a_change_without_the_token_or_from_another_site_is_refused(
    headers: dict[str, str],
) -> None:
    response = client(build()).post("/api/courses/6/probe", headers=headers)
    assert_refused(response, 403, "not_from_the_page")


def test_without_the_public_address_no_change_is_accepted() -> None:
    app = build(settings=WebSettings())
    response = client(app).post("/api/courses/6/probe", headers=change_headers())
    assert_refused(response, 503, "csrf_not_configured")


def test_reading_needs_no_csrf_token() -> None:
    assert client(build()).get("/api/courses/6/probe").status_code == 200


def test_the_public_address_comes_from_the_shared_variable() -> None:
    settings = WebSettings.from_env({"GATEWAY_BASE_URL": BASE + "/"})
    assert settings.gateway_base_url == BASE
    with pytest.raises(ConfigError, match="GATEWAY_BASE_URL"):
        WebSettings.from_env({"GATEWAY_BASE_URL": "ftp://gateway.lab.invalid"})


# --- every route is guarded (design §6.1) -------------------------------------------------------


def test_the_service_has_no_route_without_its_checks() -> None:
    assert unguarded_routes(create_app(WebSettings())) == []
    assert unguarded_routes(build()) == []


def test_a_route_without_its_checks_is_found() -> None:
    app = build()
    access = app.state.require_course_access

    @app.get("/api/lessons")  # outside a course
    def outside() -> dict[str, str]:
        return {}

    @app.get("/api/courses/{course}/open")  # no course access
    def open_route(course: str) -> dict[str, str]:
        return {}

    @app.post("/api/courses/{course}/unsafe")  # a change without the CSRF check
    def unsafe(checked: CourseAccess = Depends(access)) -> dict[str, str]:
        return {}

    assert unguarded_routes(app) == [
        "GET /api/lessons",
        "GET /api/courses/{course}/open",
        "POST /api/courses/{course}/unsafe",
    ]


def test_a_router_without_the_csrf_check_is_found() -> None:
    # Review on #411: an included router is one object in app.routes; its routes are checked.
    app = build()
    access = app.state.require_course_access
    router = APIRouter(prefix="/api/courses/{course}")

    @router.get("/listed")
    def listed(checked: CourseAccess = Depends(access)) -> dict[str, str]:
        return {}

    @router.post("/unsafe")
    def unsafe(checked: CourseAccess = Depends(access)) -> dict[str, str]:
        return {}

    app.include_router(router)
    assert unguarded_routes(app) == ["POST /api/courses/{course}/unsafe"]


def test_checks_on_an_included_router_count_and_prefixes_add_up() -> None:
    app = build()
    access, csrf = app.state.require_course_access, app.state.require_csrf
    inner = APIRouter(prefix="/{course}")

    @inner.post("/changed")
    def changed(course: str) -> dict[str, str]:
        return {}

    @inner.get("/open")
    def open_route(course: str) -> dict[str, str]:
        return {}

    outer = APIRouter()
    outer.include_router(inner, prefix="/courses")
    # Both checks on the outer include: every route below has them.
    app.include_router(
        outer, prefix="/api", dependencies=[Depends(access), Depends(csrf)]
    )
    other = APIRouter()
    other.include_router(inner, prefix="/courses")
    app.include_router(
        other, prefix="/api/v2"
    )  # the same routes with no checks, elsewhere
    assert unguarded_routes(app) == [
        "POST /api/v2/courses/{course}/changed",
        "GET /api/v2/courses/{course}/open",
    ]


def test_a_mounted_app_is_reported() -> None:
    app = build()
    other = FastAPI()

    @other.post("/anything")
    def anything() -> dict[str, str]:
        return {}

    app.mount("/api/other", other)
    assert unguarded_routes(app) == ["Mount /api/other"]


def test_every_new_code_has_a_message_and_a_hint() -> None:
    for code in (
        "course_not_found",
        "course_not_linked",
        "database_not_configured",
        "database_unavailable",
        "not_from_the_page",
        "csrf_not_configured",
    ):
        message, hint = messages.ERRORS[code]
        assert message.endswith(".") and hint.endswith(".")


def test_a_refusal_is_never_cached() -> None:
    response = client(build(links=Links({}))).get("/api/courses/6/probe")
    assert response.headers["Cache-Control"] == "no-store"


def test_the_refusal_class_is_the_session_clients() -> None:
    # One exception handler answers both the session client's and course access's refusals.
    with pytest.raises(AccessRefused):
        from grading.web.course_access import refused

        raise refused(404, "course_not_found")

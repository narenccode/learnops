"""The grading web service app: a request id and one log line for every request, /health, the
session of the LTI gateway, course access and the CSRF check (design §6.1; PRD SEC-01, SEC-02,
SEC-09, OPS-03, OPS-04, UI-05).

Every refusal is `{code, message, hint}` (messages.ERRORS). Every route other than `/health` and
`/api/session` is under `/api/courses/{course}` and depends on `require_course_access`; every
route that changes something also depends on `require_csrf`. `unguarded_routes` lists any route
that breaks this, and a test keeps that list empty. The first course route is the fetch
(`fetch_route.py`).

The one exception is the built review pages at `/app/` (`GRADING_STATIC_DIR`): static files that
hold no data and are the same for everyone, served by `libs/page_server` with its security headers.
Every piece of data they show comes from the routes above, with the same checks.
"""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Final

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.routing import APIRoute
from starlette.routing import Mount
from pydantic import BaseModel

from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token
from page_server import Pages, content_security_policy

from .. import __version__, messages
from .auth import GatewaySessions
from .config import WebSettings
from .fetch_route import Fetches, PostgresFetches, add_fetch_route
from .jobs_route import Jobs, PostgresJobs, add_jobs_routes
from .approve_route import Approvals, PostgresApprovals, add_approve_routes
from .assignment_route import Assignments, PostgresAssignments, add_assignment_routes
from .decision_route import Decisions, PostgresDecisions, add_decision_routes
from .review_route import PostgresReviews, Reviews, add_review_read_routes
from .redraft_route import PostgresRedrafts, Redrafts, add_redraft_route
from .write_route import PostgresWrites, Writes, add_write_route
from .flag_route import Flags, PostgresFlags, add_flag_route
from .matches_route import Matches, PostgresMatches, add_matches_route
from .retry_route import PostgresRetries, Retries, add_retry_route
from .course_access import (
    CourseAccess,
    CourseLinks,
    PostgresCourseLinks,
    check_course,
)
from .course_access import refused as refusal

from .health import RECENT_S, DatabaseDown, Health, Heartbeats, PostgresHeartbeats
from .logs import LOGGER_NAME, configure_logging

SERVICE: str = "grading-web"
REQUEST_ID_HEADER = "X-Request-Id"
# A caller may send an id to follow a request across services; anything else is replaced.
_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
# The only routes outside a course (design §6.1): no data of any course.
OUTSIDE_A_COURSE: Final = frozenset({"/health", "/api/session"})
PAGES_PATH: Final = "/app"
PAGES_REDIRECT_MARK: Final = "is_the_pages_redirect"
COURSE_ROOT: Final = "/api/courses/{course}"
CHANGING: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})

log = logging.getLogger("grading.web")


class Course(BaseModel):
    id: str
    title: str | None = None


class SessionView(BaseModel):
    """What the browser may know: no name, email, `sub` or cookie.

    `csrf_token` is the one value the page sends back in `X-LearnOps-CSRF` on every change
    (SEC-09). It is derived from the session cookie, which the page's script cannot read, and is
    exactly what `require_csrf` expects. A secret for as long as the session lives: never logged.
    """

    role: str
    course: Course
    csrf_token: str


def create_app(
    settings: WebSettings | None = None,
    *,
    sessions: SessionSource | None = None,
    heartbeats: Heartbeats | None = None,
    course_links: CourseLinks | None = None,
    fetches: Fetches | None = None,
    jobs: Jobs | None = None,
    reviews: Reviews | None = None,
    approvals: Approvals | None = None,
    decisions: Decisions | None = None,
    writes: Writes | None = None,
    redrafts: Redrafts | None = None,
    assignments: Assignments | None = None,
    flags: Flags | None = None,
    matches: Matches | None = None,
    retries: Retries | None = None,
) -> FastAPI:
    """`sessions`, `heartbeats`, `course_links` and `fetches` are for tests; the service builds
    them from the settings."""
    settings = settings or WebSettings.from_env(os.environ)
    if sessions is None and settings.lti_gateway_url:
        sessions = GatewaySessions(
            settings.lti_gateway_url,
            timeout_seconds=settings.lti_gateway_timeout_seconds,
        )
    if heartbeats is None and settings.database_url:
        heartbeats = PostgresHeartbeats(
            settings.database_url, settings.database_timeout_seconds
        )
    if course_links is None and settings.database_url:
        course_links = PostgresCourseLinks(
            settings.database_url, settings.database_timeout_seconds
        )
    if fetches is None and settings.database_url:
        fetches = PostgresFetches(
            settings.database_url, settings.database_timeout_seconds, settings.queue
        )
    if jobs is None and settings.database_url:
        jobs = PostgresJobs(settings.database_url, settings.database_timeout_seconds)
    if reviews is None and settings.database_url:
        reviews = PostgresReviews(
            settings.database_url, settings.database_timeout_seconds
        )
    if approvals is None and settings.database_url:
        approvals = PostgresApprovals(
            settings.database_url, settings.database_timeout_seconds
        )
    if decisions is None and settings.database_url:
        decisions = PostgresDecisions(
            settings.database_url, settings.database_timeout_seconds
        )
    if redrafts is None and settings.database_url:
        redrafts = PostgresRedrafts(
            settings.database_url, settings.database_timeout_seconds, settings.queue
        )
    if writes is None and settings.database_url:
        writes = PostgresWrites(
            settings.database_url, settings.database_timeout_seconds, settings.queue
        )
    if assignments is None and settings.database_url:
        assignments = PostgresAssignments(
            settings.database_url, settings.database_timeout_seconds
        )
    if flags is None and settings.database_url:
        flags = PostgresFlags(settings.database_url, settings.database_timeout_seconds)
    if matches is None and settings.database_url:
        matches = PostgresMatches(
            settings.database_url, settings.database_timeout_seconds
        )
    if retries is None and settings.database_url:
        retries = PostgresRetries(
            settings.database_url, settings.database_timeout_seconds, settings.queue
        )
    base_url = settings.gateway_base_url
    if not logging.getLogger(LOGGER_NAME).handlers:
        configure_logging(settings.log_level)

    # No interactive documents: the service exposes only the routes below.
    app = FastAPI(
        title="LearnOps grading assistant",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def request_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        supplied = request.headers.get(REQUEST_ID_HEADER, "")
        request_id = supplied if _REQUEST_ID.fullmatch(supplied) else str(uuid.uuid4())
        started = time.perf_counter()
        extra: dict[str, object] = {"request_id": request_id}
        try:
            response = await call_next(request)
        except Exception as error:  # noqa: BLE001 - logged by class name only, answered as 500
            extra["error_type"] = type(error).__name__
            response = JSONResponse({"code": "internal_error"}, status_code=500)
        response.headers[REQUEST_ID_HEADER] = request_id
        # The route template, never the raw path, query or headers: any can hold a name or token.
        template = getattr(request.scope.get("route"), "path", None)
        principal = getattr(request.state, "principal", None)
        extra |= {
            "action": f"{request.method} {template}" if template else "unmatched",
            "status": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        if principal is not None:  # who and where, from a checked session
            extra |= {"user": principal.sub, "course": principal.context_id}
        log.info("request", extra=extra)
        return response

    @app.exception_handler(AccessRefused)
    async def refused(_request: Request, error: AccessRefused) -> JSONResponse:
        message, hint = messages.ERRORS[error.code]
        response = JSONResponse(
            {"code": error.code, "message": message, "hint": hint},
            status_code=error.status,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    def require_principal(request: Request) -> Principal:
        """The checked session of this request, or a refusal (SEC-02)."""
        if sessions is None:
            raise AccessRefused(
                503,
                "gateway_not_configured",
                messages.ERRORS["gateway_not_configured"][0],
            )
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(
                401, "session_ended", messages.ERRORS["session_ended"][0]
            )
        principal = sessions.session(cookie)
        request.state.principal = principal
        return principal

    def require_course_access(
        course: str, principal: Principal = Depends(require_principal)
    ) -> CourseAccess:
        """The URL's course, if this session may work on it (SEC-02; design §6.1)."""
        if course_links is None:
            raise refusal(503, "database_not_configured")
        return CourseAccess(principal, check_course(principal, course, course_links))

    def require_csrf(request: Request) -> None:
        """A change must carry the session's CSRF token and come from our own site (SEC-09)."""
        if base_url is None:
            raise refusal(503, "csrf_not_configured")
        if not csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            raise refusal(403, "not_from_the_page")

    # Course routes (later pull requests, and the tests) take the two checks from here.
    app.state.require_course_access = require_course_access
    app.state.require_csrf = require_csrf
    add_fetch_route(app, fetches)
    add_jobs_routes(app, jobs)
    add_review_read_routes(app, reviews)
    add_approve_routes(app, approvals)
    add_decision_routes(app, decisions)
    add_write_route(app, writes)
    add_redraft_route(app, redrafts)
    add_assignment_routes(app, assignments)
    add_flag_route(app, flags)
    add_matches_route(app, matches)
    add_retry_route(app, retries)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        database, workers = "not_configured", None
        if heartbeats is not None:
            try:
                workers = heartbeats.recent_workers(RECENT_S)
                database = "ok"
            except DatabaseDown:
                database = "unreachable"
        status = messages.HEALTH_OK if database == "ok" else messages.HEALTH_DEGRADED
        return Health(
            status=status,
            service=SERVICE,
            version=__version__,
            database=database,
            workers_recent=workers,
        )

    @app.get("/api/session", response_model=SessionView)
    def session_view(
        request: Request, principal: Principal = Depends(require_principal)
    ) -> JSONResponse:
        view = SessionView(
            role=principal.role,
            course=Course(id=principal.context_id, title=principal.context_title),
            # require_principal has accepted this cookie, so it is present and well formed.
            csrf_token=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
        )
        response = JSONResponse(view.model_dump())
        response.headers["Cache-Control"] = "no-store"
        return response

    if settings.static_dir is not None:
        pages_with_slash = f"{settings.public_prefix}{PAGES_PATH}/"

        @app.get(PAGES_PATH, include_in_schema=False)
        def pages_slash() -> RedirectResponse:
            # The framework's own redirect uses the path it sees, which a proxy has shortened.
            return RedirectResponse(pages_with_slash, status_code=308)

        setattr(pages_slash, PAGES_REDIRECT_MARK, True)

        # Moodle may not frame them (frame-ancestors 'self'): the launch opens a new window,
        # because the session cookie is SameSite=Lax.
        app.mount(
            PAGES_PATH,
            Pages(directory=settings.static_dir, policy=content_security_policy()),
            name="pages",
        )
    return app


def _calls(dependant: Any) -> set[Any]:
    found = {dependant.call}
    for sub in dependant.dependencies:
        found |= _calls(sub)
    return found


def unguarded_routes(app: FastAPI) -> list[str]:
    """Routes that break the rule in this module's docstring, as "METHOD path".

    Routers added with `include_router` are walked into, with their prefix and their own
    dependencies. Anything else that is not a plain route (a mounted app, or a route type this
    check does not know) is reported, so the check fails closed (review on #411).
    """
    bad: list[str] = []
    _walk(
        app.routes,
        "",
        frozenset(),
        app.state.require_course_access,
        app.state.require_csrf,
        bad,
    )
    return bad


def _is_the_pages(route: Any, prefix: str) -> bool:
    """Only the page server mounted at exactly `/app` is let through: any other mount, or another
    app at `/app`, is still reported."""
    return (
        isinstance(route, Mount)
        and prefix + route.path == PAGES_PATH
        and isinstance(route.app, Pages)
    )


def _is_the_pages_redirect(route: Any, prefix: str) -> bool:
    """Only the redirect from `/app` to `/app/` made in create_app is let through: it holds no
    data. Any other route at `/app` is still reported."""
    return (
        isinstance(route, APIRoute)
        and prefix + route.path == PAGES_PATH
        and route.methods == {"GET"}
        and getattr(route.endpoint, PAGES_REDIRECT_MARK, False) is True
    )


def _walk(
    routes: Any,
    prefix: str,
    inherited: frozenset[Any],
    access: Any,
    csrf: Any,
    bad: list[str],
) -> None:
    for route in routes:
        # FastAPI's included router (`_IncludedRouter`, a private class): found by its fields.
        context = getattr(route, "include_context", None)
        inner = getattr(route, "original_router", None)
        if context is not None and inner is not None:
            extra = frozenset(d.dependency for d in context.dependencies)
            _walk(
                inner.routes,
                prefix + context.prefix,
                inherited | extra,
                access,
                csrf,
                bad,
            )
            continue
        if _is_the_pages(route, prefix):
            continue
        if _is_the_pages_redirect(route, prefix):
            continue
        if not isinstance(route, APIRoute):
            bad.append(f"{type(route).__name__} {prefix}{getattr(route, 'path', '')}")
            continue
        path = prefix + route.path
        if path in OUTSIDE_A_COURSE:
            continue
        calls = _calls(route.dependant) | inherited
        in_a_course = path == COURSE_ROOT or path.startswith(COURSE_ROOT + "/")
        for method in sorted(route.methods or ()):
            if (
                not in_a_course
                or access not in calls
                or (method in CHANGING and csrf not in calls)
            ):
                bad.append(f"{method} {path}")

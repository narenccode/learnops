"""The grading web service app: a request id and one log line for every request, /health, and the
session of the LTI gateway (design §6.1; PRD SEC-01, SEC-02, OPS-03, OPS-04, UI-05).

Every refusal is `{code, message, hint}` (messages.ERRORS). No course routes and no POST routes
yet: course access and CSRF (SEC-09) come with the first routes that need them.
"""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource

from .. import __version__, messages
from .auth import GatewaySessions
from .config import WebSettings
from .health import RECENT_S, DatabaseDown, Health, Heartbeats, PostgresHeartbeats
from .logs import LOGGER_NAME, configure_logging

SERVICE: str = "grading-web"
REQUEST_ID_HEADER = "X-Request-Id"
# A caller may send an id to follow a request across services; anything else is replaced.
_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")

log = logging.getLogger("grading.web")


class Course(BaseModel):
    id: str
    title: str | None = None


class SessionView(BaseModel):
    """What the browser may know: no name, email, `sub` or cookie."""

    role: str
    course: Course


def create_app(
    settings: WebSettings | None = None,
    *,
    sessions: SessionSource | None = None,
    heartbeats: Heartbeats | None = None,
) -> FastAPI:
    """`sessions` and `heartbeats` are for tests; the service builds them from the settings."""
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
    def session_view(principal: Principal = Depends(require_principal)) -> JSONResponse:
        view = SessionView(
            role=principal.role,
            course=Course(id=principal.context_id, title=principal.context_title),
        )
        response = JSONResponse(view.model_dump())
        response.headers["Cache-Control"] = "no-store"
        return response

    return app

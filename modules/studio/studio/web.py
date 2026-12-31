"""Studio web service: GET /health, a request id on every request, the access log, and the session.

Run: `uvicorn studio.web:create_app --factory --host 0.0.0.0 --port 8000` (the Docker image does).
Every route except /health needs a session of the LTI gateway (`studio.auth`, FR-S-10). The package routes
(`studio.packages_web`) come with this service: list, open, export and create. Saving a new version comes later.
"""

import logging
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from studio import messages
from studio.auth import (
    SESSION_COOKIE,
    AccessRefused,
    GatewaySessions,
    Principal,
    SessionSource,
)
from studio.config import Settings, load_or_exit
from studio.course_access import CourseLinks
from studio.db import (
    PostgresCourseLinks,
    PostgresPackages,
    read_only_connection,
    writable_connection,
)
from studio.health import Health, health_payload
from studio.logs import LOGGER_NAME, configure_logging
from studio.activity_save_web import add_activity_save_routes
from studio.activity_web import add_activity_routes
from studio.builds_web import add_build_routes
from studio.imports_web import add_import_routes
from studio.packages_web import PackageSource, add_package_routes
from studio.practice_web import add_practice_routes
from studio.preview_web import add_preview_routes

SERVICE_NAME = "studio-web"
REQUEST_ID_HEADER = "X-Request-Id"
# A caller may supply an id so that a request can be followed across services. Anything else is replaced.
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

log = logging.getLogger("studio.web")


class Course(BaseModel):
    id: str
    title: str | None = None


class SessionView(BaseModel):
    """What the front end may know about the session. No name, email, `sub` or cookie."""

    role: str
    course: Course


def _serve_pages(app: FastAPI, env: Mapping[str, str]) -> None:
    """Serve the built pages at /app/ when `STUDIO_STATIC_DIR` names a folder that holds them (the Docker
    image does). The pages use relative links, so a path prefix in front of the service works; the launch
    address should end in `/app/` (`/app` is redirected there, keeping any prefix). The files are the same for everyone: the data they load comes from the
    routes above, which check the session."""
    raw = env.get("STUDIO_STATIC_DIR", "").strip()
    if raw and (Path(raw) / "index.html").is_file():
        from fastapi.responses import RedirectResponse
        from page_server import Pages

        @app.get("/app", include_in_schema=False)
        def pages_without_the_slash() -> RedirectResponse:
            # A relative address, so a path prefix and https set by the proxy in front are kept: the mount's own
            # redirect is built from the request and loses both (OPS-01).
            return RedirectResponse("app/", status_code=308)

        app.mount("/app", Pages(directory=raw, policy=_pages_policy()), name="pages")


# The one style block of a preview frame (frontend/src/previewFrame.ts). A stylesheet file is no way round
# it: a sandboxed frame has no origin of its own, so the browser refuses the file under `'self'`.
_PREVIEW_STYLE_HASH = "'sha256-Ag6VacEz9kdcbP/n8dJNJyXNuXbvYVfzQ+JwMOs2BuM='"


def _pages_policy() -> str:
    """The shared policy (SEC-05) with that style block and the two things the cleaned HTML of a preview may hold (`page_html`):
    a `text-align` style attribute on a table cell and an image written as data. A preview frame takes
    this policy over from the page that holds it."""
    from page_server import content_security_policy

    shared = content_security_policy()
    with_data_images = shared.replace("img-src 'self'", "img-src 'self' data:")
    with_frame_style = with_data_images.replace(
        "style-src 'self'", f"style-src 'self' {_PREVIEW_STYLE_HASH}"
    )
    return f"{with_frame_style}; style-src-attr 'unsafe-inline'"


def create_app(
    settings: Settings | None = None,
    *,
    sessions: SessionSource | None = None,
    course_links: CourseLinks | None = None,
    packages: PackageSource | None = None,
) -> FastAPI:
    """`sessions`, `course_links` and `packages` are for tests; the service asks the gateway named by
    STUDIO_LTI_GATEWAY_URL, reads `shared.course_link` from STUDIO_DATABASE_URL and reads packages from
    that database and the folder STUDIO_STORAGE_ROOT."""
    settings = settings or load_or_exit(os.environ)
    if sessions is None and settings.lti_gateway_url:
        sessions = GatewaySessions(
            settings.lti_gateway_url,
            timeout_seconds=settings.lti_gateway_timeout_seconds,
        )
    if course_links is None and settings.database_url:
        url, timeout = settings.database_url, settings.database_timeout_seconds
        course_links = PostgresCourseLinks(
            lambda: read_only_connection(url, timeout_seconds=timeout)
        )
    if packages is None and settings.database_url and settings.storage:
        from media_storage.config import create_store

        url, timeout = settings.database_url, settings.database_timeout_seconds
        packages = PostgresPackages(
            lambda: read_only_connection(url, timeout_seconds=timeout),
            create_store(settings.storage),
            lambda: writable_connection(url, timeout_seconds=timeout),
        )
    # Under uvicorn nothing has set up logging yet, so do it here; a caller that already did (the
    # tests do) keeps its own handler.
    if not logging.getLogger(LOGGER_NAME).handlers:
        configure_logging(settings.log_level)

    # No interactive docs: the skeleton exposes only what a route below declares.
    app = FastAPI(
        title="LearnOps Course Studio", docs_url=None, redoc_url=None, openapi_url=None
    )

    app.state.course_links = course_links
    app.state.packages = packages

    @app.middleware("http")
    async def request_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        supplied = request.headers.get(REQUEST_ID_HEADER, "")
        request_id = supplied if VALID_REQUEST_ID.match(supplied) else str(uuid.uuid4())
        started = time.perf_counter()
        status = 500
        error_type: str | None = None
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception as error:  # noqa: BLE001 - logged by class name only, then answered as a 500
            error_type = type(error).__name__
            response = JSONResponse(
                {"detail": "Internal Server Error"}, status_code=500
            )
        response.headers[REQUEST_ID_HEADER] = request_id

        # The route template ("/api/packages/{id}"), never the raw path, query or headers: any of them
        # can hold a token or a name. An unmatched path is not logged at all.
        route = request.scope.get("route")
        template = getattr(route, "path", None)
        action = f"{request.method} {template}" if template else "unmatched"
        extra: dict[str, object] = {
            "request_id": request_id,
            "action": action,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        if error_type:
            extra["error_type"] = error_type
        principal = getattr(request.state, "principal", None)
        if (
            principal is not None
        ):  # who and where, from a checked session; never a name or email
            extra["user"] = principal.sub
            extra["course"] = principal.context_id
        log.info("request", extra=extra)
        return response

    @app.exception_handler(AccessRefused)
    async def access_refused(_request: Request, refused: AccessRefused) -> JSONResponse:
        response = JSONResponse(
            {"error": refused.code, "message": refused.message},
            status_code=refused.status,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    def require_principal(request: Request) -> Principal:
        """The checked session of this request, or a refusal (SEC-02). Used by every route but /health."""
        if sessions is None:
            raise AccessRefused(
                503, "gateway_not_configured", messages.GATEWAY_NOT_CONFIGURED
            )
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        principal = sessions.session(cookie)
        request.state.principal = principal
        return principal

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return health_payload(SERVICE_NAME)

    @app.get("/api/session", response_model=SessionView)
    def session_view(principal: Principal = Depends(require_principal)) -> JSONResponse:
        view = SessionView(
            role=principal.role,
            course=Course(id=principal.context_id, title=principal.context_title),
        )
        response = JSONResponse(view.model_dump(exclude_none=True))
        response.headers["Cache-Control"] = "no-store"
        return response

    add_package_routes(app, require_principal, settings)
    add_preview_routes(app, require_principal, settings)
    add_activity_routes(app, require_principal, settings)
    add_activity_save_routes(app, require_principal, settings)
    add_build_routes(app, require_principal, settings)
    add_import_routes(app, require_principal, settings)
    add_practice_routes(app, require_principal, settings)
    _serve_pages(app, os.environ)
    return app

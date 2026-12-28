"""The checker's web API for mentors (FR-C-09; checker design §6.1).

Every route except /health needs a session of the LTI gateway, and each mentor sees only the runs of
the course they launched from (SEC-02). An upload is stored and queued; the check itself runs in the
worker, never inside a request (OPS-10).

Run: `uvicorn checker.web:create_app --factory --no-access-log` with `modules/checker` and `libs` on
PYTHONPATH. The route names are a Proposal that follows Course Studio's `/api/...` style.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from audit_log import AuditEntry, AuditError, record
from fastapi import Depends, FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from gateway_session import (
    MESSAGE_CODES,
    SESSION_COOKIE,
    AccessRefused,
    GatewaySessions,
    Principal,
    SessionSource,
)
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token
from page_server import Pages, content_security_policy
from python_multipart.exceptions import MultipartParseError
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException

from . import messages, runs, uploads
from .check import today
from .errors import UsageError

TOOL = "checker"
DATABASE_VARIABLE = "CHECKER_DATABASE_URL"
UPLOAD_DIR_VARIABLE = "CHECKER_UPLOAD_DIR"
_MB = 1024 * 1024
_FORM_OVERHEAD = 64 * 1024  # the multipart lines around the one file
_CONNECT_TIMEOUT_SECONDS = 5

Connect = Callable[[], Any]  # a context manager giving a psycopg connection


@dataclass(frozen=True)
class WebSettings:
    database_url: str
    upload_dir: Path
    gateway_url: str
    public_url: (
        str  # the address users open; the Origin of an upload must match it (SEC-09)
    )
    max_upload_bytes: int = uploads.DEFAULT_MAX_UPLOAD_MB * _MB
    gateway_timeout_seconds: float = 5.0
    static_dir: Path | None = None  # the built pages, served at /app/

    def __repr__(self) -> str:  # the database address holds a password
        return "WebSettings(...)"


def load_settings(environ: Mapping[str, str]) -> WebSettings:
    def need(name: str) -> str:
        value = environ.get(name, "").strip()
        if not value:
            raise UsageError(messages.WEB_SETTING_MISSING.format(name=name))
        return value

    def address(name: str) -> str:
        value = need(name)
        if not value.startswith(("http://", "https://")):
            raise UsageError(messages.WEB_SETTING_ADDRESS.format(name=name))
        return value

    def positive(name: str, default: int) -> int:
        text = environ.get(name, "").strip() or str(default)
        if not (text.isascii() and text.isdigit() and 0 < int(text) <= 100_000):
            raise UsageError(messages.WEB_SETTING_NUMBER.format(name=name))
        return int(text)

    upload_dir = Path(need(UPLOAD_DIR_VARIABLE))
    if not upload_dir.is_dir():
        raise UsageError(messages.WEB_SETTING_FOLDER.format(name=UPLOAD_DIR_VARIABLE))
    static = environ.get("CHECKER_STATIC_DIR", "").strip()
    return WebSettings(
        static_dir=Path(static) if static else None,
        database_url=need(DATABASE_VARIABLE),
        upload_dir=upload_dir,
        gateway_url=address("CHECKER_LTI_GATEWAY_URL"),
        public_url=address("GATEWAY_BASE_URL"),
        max_upload_bytes=positive(
            "CHECKER_MAX_UPLOAD_MB", uploads.DEFAULT_MAX_UPLOAD_MB
        )
        * _MB,
        gateway_timeout_seconds=positive("CHECKER_LTI_GATEWAY_TIMEOUT_SECONDS", 5),
    )


class _Refused(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


_SESSION_MESSAGES = {
    code: getattr(messages, f"WEB_{code.upper()}") for code in MESSAGE_CODES
}


def _settings_or_exit() -> WebSettings:
    try:
        today()  # a missing or unknown SITE_TIMEZONE stops the start, not the first upload
        return load_settings(os.environ)
    except UsageError as error:
        log_line("start_failed", level="ERROR", message=str(error))
        raise SystemExit(2) from None


def create_app(
    settings: WebSettings | None = None,
    *,
    sessions: SessionSource | None = None,
    connect: Connect | None = None,
) -> FastAPI:
    """`sessions` and `connect` are for tests."""
    config = settings or _settings_or_exit()
    source = sessions or GatewaySessions(
        config.gateway_url,
        tool=TOOL,
        messages=_SESSION_MESSAGES,
        timeout_seconds=config.gateway_timeout_seconds,
    )

    @contextmanager
    def database() -> Iterator[Any]:
        if connect is not None:
            with connect() as connection:
                yield connection
            return
        with psycopg.connect(
            config.database_url,
            autocommit=True,
            connect_timeout=_CONNECT_TIMEOUT_SECONDS,
        ) as connection:
            yield connection

    app = FastAPI(
        title="LearnOps Course Checker", docs_url=None, redoc_url=None, openapi_url=None
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next: Any) -> Response:
        try:
            response: Response = await call_next(request)
        except Exception as error:  # noqa: BLE001 - logged by class name only, then answered
            log_line("request_error", level="ERROR", error=type(error).__name__)
            response = _answer(500, "internal_error", messages.WEB_INTERNAL_ERROR)
        response.headers["Cache-Control"] = "no-store"
        # The route template, never the raw path or query: either can hold a token or a name.
        route = getattr(request.scope.get("route"), "path", None)
        principal = getattr(request.state, "principal", None)
        log_line(
            "request",
            action=f"{request.method} {route}" if route else "unmatched",
            status=response.status_code,
            user=principal.sub if principal else None,
            course=principal.context_id if principal else None,
        )
        return response

    @app.exception_handler(AccessRefused)
    async def access_refused(_: Request, refused: AccessRefused) -> JSONResponse:
        return _answer(refused.status, refused.code, refused.message)

    @app.exception_handler(_Refused)
    async def refused_request(_: Request, refused: _Refused) -> JSONResponse:
        return _answer(refused.status, refused.code, refused.message)

    @app.exception_handler(uploads.UploadRefused)
    async def upload_refused(
        _: Request, refused: uploads.UploadRefused
    ) -> JSONResponse:
        status = 413 if refused.code == "upload_too_large" else 400
        return _answer(status, refused.code, refused.message)

    async def unavailable(_: Request, error: Exception) -> JSONResponse:
        log_line("request_error", level="ERROR", error=type(error).__name__)
        return _answer(503, "storage_unavailable", messages.WEB_STORAGE_UNAVAILABLE)

    for kind in (psycopg.Error, AuditError, OSError):
        app.add_exception_handler(kind, unavailable)

    def require_principal(request: Request) -> Principal:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.WEB_SESSION_ENDED)
        principal = source.session(cookie)
        request.state.principal = principal
        return principal

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"service": "checker-web", "status": "ok"}

    @app.get("/api/session")
    def session_view(
        request: Request, principal: Principal = Depends(require_principal)
    ) -> dict[str, Any]:
        course = {"id": principal.context_id, "title": principal.context_title}
        # The page sends the token back in the X-LearnOps-CSRF header when it uploads.
        return {
            "role": principal.role,
            "course": course,
            "csrf_token": csrf_token(request.cookies[SESSION_COOKIE]),
        }

    @app.get("/api/runs")
    def list_runs(principal: Principal = Depends(require_principal)) -> dict[str, Any]:
        with database() as connection:
            found = runs.list_for_course(
                connection, iss=principal.iss, context_id=principal.context_id
            )
        return {"runs": [_summary(run) for run in found]}

    @app.get("/api/runs/{run_id}")
    def one_run(
        run_id: str, principal: Principal = Depends(require_principal)
    ) -> dict[str, Any]:
        try:
            wanted = UUID(run_id)
        except ValueError:
            raise _Refused(404, "run_not_found", messages.WEB_RUN_NOT_FOUND) from None
        with database() as connection:
            run = runs.get_for_course(
                connection, wanted, iss=principal.iss, context_id=principal.context_id
            )
        if run is None:  # unknown and another course's look the same
            raise _Refused(404, "run_not_found", messages.WEB_RUN_NOT_FOUND)
        return {**_summary(run), "results": run.results}

    def remove_leftovers() -> None:
        try:
            with database() as connection:
                removed = uploads.remove_leftovers(connection, config.upload_dir)
        except (psycopg.Error, OSError) as error:  # never a reason to refuse an upload
            log_line("cleanup_failed", level="ERROR", error=type(error).__name__)
            return
        if removed:
            log_line("leftover_uploads_removed", count=removed)

    async def read_form(request: Request) -> FormData:
        try:
            return await request.form(max_files=1, max_fields=1)
        except (
            HTTPException,
            MultiPartException,
            MultipartParseError,
            KeyError,
            ValueError,
        ):
            raise _Refused(
                400, "upload_unreadable", messages.WEB_UPLOAD_UNREADABLE
            ) from None

    def queue(file: UploadFile, principal: Principal) -> UUID:
        remove_leftovers()
        owner = runs.Owner(principal.iss, principal.context_id, principal.sub)
        with database() as connection, connection.transaction():

            def audit(run_id: UUID) -> None:
                entry = AuditEntry(
                    module="checker",
                    actor=principal.sub,
                    action="run.queue",
                    iss=principal.iss,
                    lti_context_id=principal.context_id,
                    object_ids={"run_id": str(run_id)},
                )
                record(connection, entry)

            return uploads.queue_backup(
                connection,
                file.file,
                file.filename or "",
                owner=owner,
                run_date=today(),
                upload_dir=config.upload_dir,
                max_bytes=config.max_upload_bytes,
                on_queued=audit,
            )

    @app.post("/api/runs", status_code=202)
    async def start_run(request: Request) -> dict[str, str]:
        # The body is read only after the session, the CSRF token and the size have passed. A route
        # parameter for the file would make FastAPI read it first.
        principal = await run_in_threadpool(require_principal, request)
        if not csrf_ok(
            expected=csrf_token(request.cookies[SESSION_COOKIE]),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("origin"),
            base_url=config.public_url,
        ):
            raise _Refused(403, "csrf_refused", messages.WEB_CSRF_REFUSED)
        length = request.headers.get("content-length", "")
        # A chunked body is as long as it likes, whatever Content-Length says.
        chunked = "transfer-encoding" in request.headers
        if chunked or not (length.isascii() and length.isdigit()):
            raise _Refused(411, "length_required", messages.WEB_LENGTH_REQUIRED)
        limit = config.max_upload_bytes // _MB
        if int(length) > config.max_upload_bytes + _FORM_OVERHEAD:
            raise _Refused(
                413, "upload_too_large", messages.UPLOAD_TOO_LARGE.format(limit=limit)
            )
        form = await read_form(request)
        try:
            file = form.get("backup")
            if not isinstance(file, UploadFile):
                raise _Refused(400, "upload_missing", messages.WEB_UPLOAD_MISSING)
            run_id = await run_in_threadpool(queue, file, principal)
        finally:
            await form.close()
        return {"id": str(run_id), "status": "queued"}

    if config.static_dir and (config.static_dir / "index.html").is_file():
        _serve_pages(app, config.static_dir)
    return app


def _serve_pages(app: FastAPI, folder: Path) -> None:
    """The mentor page (FR-C-09). The files are the same for everyone: the data they load comes from
    the routes above, which check the session."""

    @app.get("/app", include_in_schema=False)
    def pages_without_the_slash() -> RedirectResponse:
        # Relative, so a path prefix and https set by the proxy in front are kept (OPS-01).
        return RedirectResponse("app/", status_code=308)

    pages = Pages(directory=str(folder), policy=content_security_policy())
    app.mount("/app", pages, name="pages")


def log_line(event: str, **fields: object) -> None:
    """One JSON object per line; never a token, a file name or content."""
    print(json.dumps({"event": event, **fields}), flush=True)


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": code, "message": message},
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


def _summary(run: runs.Run) -> dict[str, Any]:
    """What the page may know: no upload file name and nobody's `sub`."""
    counts = run.results.get("summary") if run.results else None
    return {
        "id": str(run.id),
        "name": run.source.name,
        "kind": run.source.kind,
        "status": run.status,
        "run_date": run.run_date.isoformat(),
        "created_at": run.created_at.isoformat(),
        "summary": counts,
    }

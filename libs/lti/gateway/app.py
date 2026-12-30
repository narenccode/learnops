"""The gateway's HTTP endpoints (FastAPI).

GET  /health                  the gateway is running
GET  /lti/jwks                the gateway's public keyset
GET|POST /lti/login           OIDC login from Moodle, handed to the verifier
POST /lti/launch/{tool}       verified launch -> session cookie -> redirect to the tool
GET  /lti/session             the current session and its CSRF token, for the tools

Run it with:  uvicorn --app-dir libs --factory lti.gateway.app:app_from_env
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import ValidationError

from lti.gateway import messages
from lti.gateway.config import (
    ALLOW_MEMORY_STORE_VARIABLE,
    GatewayConfig,
    GatewayConfigError,
    config_from_env,
)
from lti.gateway.course_link import WAIT_SECONDS, CourseLinkRecorder, writer_from_env
from lti.gateway.csrf import csrf_token
from lti.gateway.jwks import load_keyset
from lti.gateway.pg_sessions import PostgresSessionStore
from lti.gateway.routing import Tool, parse_tool, role_allowed
from lti.gateway.sessions import (
    IDLE_LIMIT_SECONDS,
    InMemorySessionStore,
    SessionRefused,
    SessionStore,
    SessionStoreUnavailable,
    authorise,
)
from lti.gateway.verifier import LaunchRefused, LaunchResult, LaunchVerifier
from lti.launch import LaunchValidator

# __Host- makes the browser insist on Secure, Path=/ and no Domain (B3 §6; ADR 0001 §8.2).
SESSION_COOKIE = "__Host-learnops-session"
STATE_COOKIE = "__Host-lti-state"
STATE_COOKIE_SECONDS = 600  # a login must finish within ten minutes

log = logging.getLogger("lti.gateway")

_REFUSALS: dict[str, tuple[int, str]] = {
    "auth": (401, messages.AUTH_FAILED),
    "context": (400, messages.CONTEXT_INVALID),
    "role": (403, messages.ROLE_REFUSED),
}
_SESSION_REFUSALS: dict[str, tuple[int, str]] = {
    "ended": (401, messages.SESSION_ENDED),
    "other_course": (403, messages.OTHER_COURSE),
    "wrong_tool": (403, messages.WRONG_TOOL),
}


def _log(event: str, **fields: str) -> None:
    """Structured JSON (PRD OPS-04). Never pass a token, name or email here (B3 §10)."""
    log.info(json.dumps({"event": event, **fields}, sort_keys=True))


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status_code=status)


def create_app(
    config: GatewayConfig,
    *,
    verifier: LaunchVerifier | None = None,
    store: SessionStore | None = None,
    clock: Callable[[], float] = time.time,
    course_links: CourseLinkRecorder | None = None,
    course_link_wait: float = WAIT_SECONDS,
) -> FastAPI:
    """Build the gateway. Without a verifier every login and launch is refused (503): the
    gateway never creates a session from an unverified launch.

    The in-memory store (also the default) is refused unless the lab setting is on."""
    if store is None and config.database_url:
        store = PostgresSessionStore(config.database_url, clock)
    in_memory = store is None or isinstance(store, InMemorySessionStore)
    if in_memory and not config.allow_memory_store:
        raise GatewayConfigError(
            messages.MEMORY_STORE_REFUSED.format(variable=ALLOW_MEMORY_STORE_VARIABLE)
        )
    sessions: SessionStore = store if store is not None else InMemorySessionStore(clock)
    # Its own threads: a launch can stop waiting for one (see the course link below).
    course_link_threads = ThreadPoolExecutor(thread_name_prefix="course-link")
    keyset = load_keyset(
        config.public_key_path
    )  # fail at start-up, not on first request
    # redirect_slashes=False: paths match exactly; a 307 would re-post the launch elsewhere.
    app = FastAPI(
        title="LearnOps LTI gateway",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )

    @app.exception_handler(SessionStoreUnavailable)
    async def store_down(
        _request: Request, error: SessionStoreUnavailable
    ) -> JSONResponse:
        # the class of the driver error only: its text can hold the address and password
        _log("session_store_unavailable", cause=str(error))
        return _error(503, "session_store_unavailable", messages.STORE_DOWN)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/lti/jwks")
    def jwks() -> dict[str, Any]:
        return keyset

    @app.api_route("/lti/login", methods=["GET", "POST"])
    async def login(request: Request) -> Response:
        params: dict[str, str] = {k: v for k, v in request.query_params.items()}
        if request.method == "POST":
            form = await request.form()
            params.update({k: v for k, v in form.items() if isinstance(v, str)})
        tool = _tool_from_target(config, params.get("target_link_uri", ""))
        if tool is None:
            _log("login_refused", reason="tool_unknown")
            return _error(404, "tool_unknown", messages.UNKNOWN_TOOL)
        if verifier is None:
            return _error(503, "not_set_up", messages.NOT_SET_UP)
        try:
            redirect = verifier.login_redirect(params, config.launch_url(tool))
        except LaunchRefused as refused:
            return _refuse(refused, tool)
        response = RedirectResponse(redirect.url, status_code=302)
        # ADR 0001 §8.1: SameSite=None so the cross-site launch POST from Moodle carries it.
        response.set_cookie(
            STATE_COOKIE,
            redirect.state,
            max_age=STATE_COOKIE_SECONDS,
            path="/",
            secure=True,
            httponly=True,
            samesite="none",
        )
        return response

    @app.post("/lti/launch/{tool_name}")
    async def launch(tool_name: str, request: Request) -> Response:
        # The tool is checked before the verifier runs, so an unknown tool uses up no state
        # or nonce.
        tool = parse_tool(tool_name)
        if tool is None or tool not in config.destinations:
            _log("launch_refused", reason="tool_unknown")
            return _error(404, "tool_unknown", messages.UNKNOWN_TOOL)
        if verifier is None:
            return _error(503, "not_set_up", messages.NOT_SET_UP)
        form = await request.form()
        id_token, state = form.get("id_token"), form.get("state")
        if not isinstance(id_token, str) or not isinstance(state, str):
            return _refuse(LaunchRefused("auth", "form_incomplete"), tool)
        # The launch must come back to the browser that started the login (login CSRF).
        cookie_state = request.cookies.get(STATE_COOKIE, "")
        # Bytes, not text: compare_digest raises TypeError on non-ASCII strings.
        if not cookie_state or not secrets.compare_digest(
            cookie_state.encode("utf-8", "surrogatepass"),
            state.encode("utf-8", "surrogatepass"),
        ):
            return _refuse(LaunchRefused("auth", "state_cookie_mismatch"), tool)
        try:
            # The posted path must be the one this login was made for, not just any tool.
            result = _validated(
                verifier.launch(id_token, state, config.launch_url(tool))
            )
        except LaunchRefused as refused:
            return _refuse(refused, tool, forget_state=True)
        if not role_allowed(tool, result.role):
            refusal = LaunchRefused("role", "role_not_allowed")
            return _refuse(refusal, tool, forget_state=True)

        old_token = request.cookies.get(SESSION_COOKIE)
        if old_token:
            # a new launch replaces any earlier session
            await run_in_threadpool(sessions.end, old_token)
        # In a thread: the database store waits on the network, and one worker serves everyone.
        token = await run_in_threadpool(sessions.create, result, tool)
        _log(
            "launch_accepted",
            tool=tool.value,
            role=result.role,
            sub=result.sub,
            context_id=result.context.id,
        )
        if course_links is not None:
            # In a thread: the Moodle call and the database wait on the network. Whatever
            # happens there, the launch goes on.
            try:
                # The thread cannot be cancelled, but each part of it has its own short limit; the
                # launch stops waiting for it after `course_link_wait` seconds. Not
                # `run_in_threadpool`: from anyio 4.17.0 cancelling it waits for the thread.
                outcome = await asyncio.wait_for(
                    asyncio.get_running_loop().run_in_executor(
                        course_link_threads, course_links.record, result
                    ),
                    course_link_wait,
                )
            except TimeoutError:
                outcome = "timeout"
            except Exception:
                outcome = "error"
            _log("course_link", outcome=str(outcome))
        response = RedirectResponse(config.destinations[tool], status_code=303)
        response.set_cookie(
            SESSION_COOKIE,
            token,
            path="/",
            secure=True,
            httponly=True,
            samesite="lax",
        )  # no Max-Age: the server ends an idle session (B3 §6; ADR 0001 §8.2)
        _forget_state(response)
        return response

    @app.get("/lti/session")
    def session(
        request: Request, tool: str | None = None, context_id: str | None = None
    ) -> Response:
        token = request.cookies.get(SESSION_COOKIE)
        wanted_tool = None
        if tool is not None:
            wanted_tool = parse_tool(tool)
            if wanted_tool is None or wanted_tool not in config.destinations:
                return _error(404, "tool_unknown", messages.UNKNOWN_TOOL)
        try:
            if not token:
                raise SessionRefused("ended")
            current = sessions.use(token)
            authorise(current, tool=wanted_tool, context_id=context_id)
        except SessionRefused as refused:
            status, message = _SESSION_REFUSALS[refused.kind]
            return _error(status, f"session_{refused.kind}", message)
        launch_view = current.launch.model_dump(mode="json")
        if launch_view["context"]["title"] is None:
            del launch_view["context"]["title"]  # B3 §3.2: omitted, never null
        body = {
            "tool": current.tool.value,
            "launch": launch_view,
            "idle_limit_seconds": IDLE_LIMIT_SECONDS,
            "csrf_token": csrf_token(token),
        }
        response = JSONResponse(body)
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


def _tool_from_target(config: GatewayConfig, target_link_uri: str) -> Tool | None:
    """Match Moodle's target link exactly against the configured launch URLs."""
    for tool in config.destinations:
        if target_link_uri == config.launch_url(tool):
            return tool
    return None


def _validated(raw: Mapping[str, Any]) -> LaunchResult:
    try:
        return LaunchResult.model_validate(dict(raw))
    except ValidationError as error:
        context_bad = any(err["loc"][:1] == ("context",) for err in error.errors())
        if context_bad:
            raise LaunchRefused("context", "context_invalid") from error
        raise LaunchRefused("auth", "result_invalid") from error


def _refuse(
    refused: LaunchRefused, tool: Tool, *, forget_state: bool = False
) -> JSONResponse:
    """Keep the state cookie unless the post proved it belongs to this login: a cross-site
    page can post junk here, and must not break the real launch that follows."""
    _log("launch_refused", tool=tool.value, reason=refused.reason)
    status, message = _REFUSALS[refused.kind]
    response = _error(status, f"launch_{refused.kind}", message)
    if forget_state:
        _forget_state(response)
    return response


def _forget_state(response: Response) -> None:
    """The state cookie is for one launch of its own login (ADR 0001 §8.1)."""
    response.delete_cookie(
        STATE_COOKIE, path="/", secure=True, httponly=True, samesite="none"
    )


def app_from_env(env: Mapping[str, str] | None = None) -> FastAPI:
    """Entry point for uvicorn: the configured Moodle site, checked by `lti.launch` (SEC-01)."""
    source = os.environ if env is None else env
    config = config_from_env(source)
    return create_app(
        config, verifier=validator_for(config), course_links=writer_from_env(source)
    )


def validator_for(config: GatewayConfig) -> LaunchValidator:
    """The validator for the registered platform: the default client id, and one registration for
    each tool that has its own (B3 §7.1; `GatewayConfig.registrations`)."""
    return LaunchValidator(list(config.registrations()))

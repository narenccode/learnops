"""`GET /lessons`, `GET /lessons/{id}`, `POST /lessons/{id}/retry` and `GET /bbb-poll` (design section 6)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token

from video import messages
from video.status.repository import Lessons

NO_STORE = {"Cache-Control": "no-store"}
# The shared session client's codes in this module's words (PRD UI-05).
SESSION_MESSAGES = {
    "session_ended": messages.SESSION_ENDED,
    "session_wrong_tool": messages.WRONG_TOOL,
    "not_allowed": messages.NOT_ALLOWED,
    "gateway_not_set_up": messages.GATEWAY_NOT_SET_UP,
    "gateway_unavailable": messages.GATEWAY_DOWN,
    "gateway_bad_answer": messages.GATEWAY_BAD_ANSWER,
}


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def add_status_routes(
    app: FastAPI, sessions: SessionSource, lessons: Lessons, base_url: str
) -> None:
    """`base_url` is the address users open, for the CSRF check's `Origin`."""

    def principal(request: Request) -> Principal:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        who = sessions.session(cookie)
        request.state.principal = who
        return who

    @app.exception_handler(AccessRefused)
    async def refused(_request: Request, error: AccessRefused) -> JSONResponse:
        return _answer(error.status, error.code, error.message)

    router = APIRouter()

    def known(lesson_id: str) -> bool:
        try:
            return str(uuid.UUID(lesson_id)) == lesson_id
        except ValueError:
            return False

    def not_found() -> JSONResponse:
        return _answer(404, "lesson_not_found", messages.LESSON_NOT_FOUND)

    @router.get("/lessons")
    def list_lessons(who: Principal = Depends(principal)) -> Any:
        return JSONResponse({"lessons": lessons.list(who)}, headers=NO_STORE)

    @router.get("/bbb-poll")
    def bbb_poll(who: Principal = Depends(principal)) -> Any:
        """When the BigBlueButton poller last finished a poll (null before the first). It is a time for the
        whole site, not for one course; any signed-in mentor or administrator may read it."""
        polled = lessons.bbb_last_poll()
        body = {"last_poll": None if polled is None else polled.isoformat()}
        return JSONResponse(body, headers=NO_STORE)

    @router.get("/lessons/{lesson_id}")
    def lesson(lesson_id: str, who: Principal = Depends(principal)) -> Any:
        found = lessons.get(who, lesson_id) if known(lesson_id) else None
        return not_found() if found is None else JSONResponse(found, headers=NO_STORE)

    @router.post("/lessons/{lesson_id}/retry")
    def retry(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if not csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            return _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        if not known(lesson_id) or lessons.get(who, lesson_id) is None:
            return not_found()
        if not lessons.retry(who, lesson_id):
            return _answer(409, "not_failed", messages.NOT_FAILED)
        return JSONResponse({"state": "queued"}, 202, headers=NO_STORE)

    app.include_router(router)

"""`PATCH /lessons/{id}/chapters`, `GET /lessons/{id}/snippet`, `POST /lessons/{id}/approve`,
`POST /lessons/{id}/discard-pending` and `POST /lessons/{id}/reprocess` (design section 6; FR-V-05, FR-V-11,
FR-V-13, C-09).

The course always comes from the checked session. A lesson of another course is "not found", never "not
allowed", so ids cannot be probed. A refused session is answered by the handler `add_status_routes` sets. Every change carries the CSRF check (SEC-09). The work itself is in the
`Review` object, so these routes can be tested without a database.
"""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token

from video import messages
from video.review import messages as review_messages

NO_STORE = {"Cache-Control": "no-store"}


class Refusal(Exception):
    """The lesson cannot be changed that way. `status` is the HTTP status, `message` says what to do."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class Review(Protocol):
    def edit_titles(self, who: Principal, lesson_id: str, titles: list[str]) -> int: ...

    def snippet(self, who: Principal, lesson_id: str) -> dict[str, str]: ...

    def approve(self, who: Principal, lesson_id: str) -> None: ...

    def discard_pending(self, who: Principal, lesson_id: str) -> None: ...

    def reprocess(self, who: Principal, lesson_id: str) -> None: ...


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def add_review_routes(
    app: FastAPI, sessions: SessionSource, review: Review, base_url: str
) -> None:
    """`base_url` is the address users open, for the CSRF check's `Origin`."""

    def principal(request: Request) -> Principal:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        who = sessions.session(cookie)
        request.state.principal = who
        return who

    router = APIRouter()

    def known(lesson_id: str) -> bool:
        try:
            return str(uuid.UUID(lesson_id)) == lesson_id
        except ValueError:
            return False

    def checked(request: Request) -> JSONResponse | None:
        """A change must come from our own page (SEC-09)."""
        ok = csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        )
        return (
            None
            if ok
            else _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        )

    def run(lesson_id: str, action: Any) -> JSONResponse:
        if not known(lesson_id):
            return _answer(404, "lesson_not_found", messages.LESSON_NOT_FOUND)
        try:
            return JSONResponse(action() or {}, headers=NO_STORE)
        except Refusal as refusal:
            return _answer(refusal.status, refusal.code, str(refusal))

    @router.patch("/lessons/{lesson_id}/chapters")
    async def titles(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (refused := checked(request)) is not None:
            return refused
        try:
            body = await request.json()
        except ValueError:
            body = None
        listed = body.get("titles") if isinstance(body, dict) else None
        if not isinstance(listed, list) or not all(isinstance(t, str) for t in listed):
            return _answer(422, "form", review_messages.BAD_BODY)
        return run(
            lesson_id, lambda: {"changed": review.edit_titles(who, lesson_id, listed)}
        )

    @router.get("/lessons/{lesson_id}/snippet")
    def snippet(lesson_id: str, who: Principal = Depends(principal)) -> Any:
        return run(lesson_id, lambda: review.snippet(who, lesson_id))

    @router.post("/lessons/{lesson_id}/approve")
    def approve(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (refused := checked(request)) is not None:
            return refused
        return run(
            lesson_id, lambda: review.approve(who, lesson_id) or {"review": "approved"}
        )

    @router.post("/lessons/{lesson_id}/discard-pending")
    def discard(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (refused := checked(request)) is not None:
            return refused
        return run(
            lesson_id,
            lambda: review.discard_pending(who, lesson_id) or {"discarded": True},
        )

    @router.post("/lessons/{lesson_id}/reprocess")
    def reprocess(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (refused := checked(request)) is not None:
            return refused
        if who.role != "administrator":  # design section 6: administrator only
            return _answer(403, "admin_only", review_messages.ADMIN_ONLY)
        response = run(
            lesson_id,
            lambda: review.reprocess(who, lesson_id)
            or {"state": "queued", "message": review_messages.QUEUED},
        )
        if response.status_code == 200:
            response.status_code = 202
        return response

    app.include_router(router)

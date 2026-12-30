"""`GET /lessons/{id}/checkpoints`, `PATCH /lessons/{id}/checkpoints/{chapter}`,
`POST /lessons/{id}/checkpoints/approve`, `POST /lessons/{id}/checkpoints/draft` and
`GET /lessons/{id}/checkpoints/download` (design 15.5; FR-V-14, C-09).

The same rules as the review routes: the course comes from the checked session, a lesson of another
course is "not found", and every change carries the CSRF check (SEC-09). Only a mentor or an
administrator may use them (learner launches are refused at the gateway too, EXT-07). The work is in
the `Checkpoints` object, so these routes are tested without a database.
"""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token

from video import messages
from video.checkpoints import review_messages
from video.review.routes import NO_STORE, Refusal

ROLES = frozenset({"mentor", "administrator"})
MOST_CHAPTERS = 99


class Checkpoints(Protocol):
    def cards(self, who: Principal, lesson_id: str) -> dict[str, Any]: ...

    def edit(
        self,
        who: Principal,
        lesson_id: str,
        chapter: int,
        questions: list[dict[str, Any]],
    ) -> dict[str, Any]: ...

    def approve(
        self, who: Principal, lesson_id: str, chapter: int | None
    ) -> dict[str, Any]: ...

    def draft(
        self, who: Principal, lesson_id: str, chapter: int | None
    ) -> dict[str, Any]: ...

    def download(self, who: Principal, lesson_id: str) -> bytes: ...


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def _chapter(value: object) -> int | None:
    """A whole number from 1 to 99, or None. A boolean is not a number here."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 1 <= value <= MOST_CHAPTERS else None


def add_checkpoint_routes(
    app: FastAPI, sessions: SessionSource, checkpoints: Checkpoints, base_url: str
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

    def refused(
        request: Request, who: Principal, lesson_id: str, *, change: bool
    ) -> JSONResponse | None:
        if who.role not in ROLES:
            return _answer(403, "not_a_mentor", review_messages.NOT_A_MENTOR)
        if not known(lesson_id):
            return _answer(404, "lesson_not_found", messages.LESSON_NOT_FOUND)
        if change and not csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            return _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        return None

    def run(action: Any) -> JSONResponse:
        try:
            return JSONResponse(action(), headers=NO_STORE)
        except Refusal as refusal:
            return _answer(refusal.status, refusal.code, str(refusal))

    async def body_of(request: Request) -> Any:
        try:
            return await request.json()
        except ValueError:
            return None

    @router.get("/lessons/{lesson_id}/checkpoints")
    def cards(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (stop := refused(request, who, lesson_id, change=False)) is not None:
            return stop
        return run(lambda: checkpoints.cards(who, lesson_id))

    @router.patch("/lessons/{lesson_id}/checkpoints/{chapter}")
    async def edit(
        lesson_id: str,
        chapter: str,
        request: Request,
        who: Principal = Depends(principal),
    ) -> Any:
        if (stop := refused(request, who, lesson_id, change=True)) is not None:
            return stop
        number = (
            _chapter(int(chapter)) if chapter.isascii() and chapter.isdigit() else None
        )
        if number is None:
            return _answer(422, "chapter", review_messages.BAD_CHAPTER)
        body = await body_of(request)
        listed = body.get("questions") if isinstance(body, dict) else None
        if not isinstance(listed, list) or not all(isinstance(q, dict) for q in listed):
            return _answer(422, "form", review_messages.BAD_BODY)
        return run(lambda: checkpoints.edit(who, lesson_id, number, listed))

    async def scope(request: Request) -> tuple[int | None, JSONResponse | None]:
        """The chapter of an approve or draft request: none means every chapter."""
        raw = await request.body()
        if not raw.strip():
            return None, None
        body = await body_of(request)
        if not isinstance(body, dict) or set(body) - {"chapter"}:
            return None, _answer(422, "form", review_messages.BAD_BODY)
        if "chapter" not in body:
            return None, None
        chapter = _chapter(body["chapter"])
        if chapter is None:
            return None, _answer(422, "chapter", review_messages.BAD_CHAPTER)
        return chapter, None

    @router.post("/lessons/{lesson_id}/checkpoints/approve")
    async def approve(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (stop := refused(request, who, lesson_id, change=True)) is not None:
            return stop
        chapter, bad = await scope(request)
        if bad is not None:
            return bad
        return run(lambda: checkpoints.approve(who, lesson_id, chapter))

    @router.post("/lessons/{lesson_id}/checkpoints/draft")
    async def draft(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if (stop := refused(request, who, lesson_id, change=True)) is not None:
            return stop
        chapter, bad = await scope(request)
        if bad is not None:
            return bad
        return run(lambda: checkpoints.draft(who, lesson_id, chapter))

    @router.get("/lessons/{lesson_id}/checkpoints/download")
    def download(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        """The zip of the approved chapters. A read, so it needs no CSRF header; the service builds it
        now and keeps nothing."""
        if (stop := refused(request, who, lesson_id, change=False)) is not None:
            return stop
        try:
            data = checkpoints.download(who, lesson_id)
        except Refusal as refusal:
            return _answer(refusal.status, refusal.code, str(refusal))
        return Response(
            data,
            media_type="application/zip",
            headers={
                **NO_STORE,
                "Content-Disposition": 'attachment; filename="checkpoints.zip"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    app.include_router(router)

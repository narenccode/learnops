"""`POST /lessons`: create a lesson from the upload form (FR-V-02, design section 6).

The course comes from the checked LTI session, never from the form; the form gives the module and
lesson numbers and titles, which become the folder names (B6.1). Only a mentor or administrator is
let in (the session client refuses everyone else), and the CSRF check of SEC-09 applies.
"""

from __future__ import annotations

from typing import Any, Protocol

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token

from video import messages
from video.lessons import messages as lesson_messages
from video.lessons.names import FormError, LessonNames, lesson_names, slugify

NO_STORE = {"Cache-Control": "no-store"}


class LessonForm(Protocol):
    def course_shortname(self, who: Principal) -> str | None:
        """The course's short name from `shared.course_link`, or None if it is not linked."""
        ...

    def create(self, who: Principal, names: LessonNames) -> str:
        """The new lesson's id; raises `FormError` if the lesson exists."""
        ...


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def _number(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise FormError(lesson_messages.BAD_FORM)
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str):
        raise FormError(lesson_messages.BAD_FORM)
    return value


def add_lesson_route(
    app: FastAPI, sessions: SessionSource, form: LessonForm, base_url: str
) -> None:
    @app.post("/lessons")
    async def create(request: Request) -> JSONResponse:
        cookie = request.cookies.get(SESSION_COOKIE)
        try:
            if not cookie:
                raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
            who = sessions.session(cookie)
        except AccessRefused as refused:
            return _answer(refused.status, refused.code, refused.message)
        request.state.principal = who
        if not csrf_ok(
            expected=csrf_token(cookie),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            return _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise FormError(lesson_messages.BAD_FORM)
            shortname = form.course_shortname(who)
            if not shortname:
                return _answer(
                    409, "course_not_linked", lesson_messages.COURSE_NOT_LINKED
                )
            names = lesson_names(
                slugify(shortname, "course"),
                _number(body.get("module_number")),
                _text(body.get("module_title")),
                _number(body.get("lesson_number")),
                _text(body.get("lesson_title")),
            )
            lesson = form.create(who, names)
        except (FormError, ValueError) as error:
            exists = str(error) == lesson_messages.LESSON_EXISTS
            message = (
                str(error) if isinstance(error, FormError) else lesson_messages.BAD_FORM
            )
            return _answer(
                409 if exists else 422, "lesson_exists" if exists else "form", message
            )
        return JSONResponse(
            {"id": lesson, "lesson": names.lesson_id, "folder": names.path},
            201,
            headers=NO_STORE,
        )

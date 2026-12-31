"""Which lesson a Moodle placement opens (FR-X-01, part; design 3.7). Mentors only until Learner
access is decided (gate 1). Added only when FEATURE_PLAYER is on."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource

from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token
from video import messages
from video.player import messages as player_messages

NO_STORE = {"Cache-Control": "no-store"}
ROLES = frozenset({"mentor", "administrator"})


class Placements(Protocol):
    def get(self, who: Principal) -> str | None:
        """The lesson id of this placement; None when there is none or it was removed."""

    def set(self, who: Principal, lesson_id: str) -> bool:
        """Store the choice; False unless the lesson is a ready one of this course."""


class PostgresPlacements:
    """`connect` opens an autocommit connection; one is used per call."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    def get(self, who: Principal) -> str | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT p.lesson FROM video.placement p JOIN video.lesson l ON l.id = p.lesson "
                "WHERE p.iss = %s AND p.lti_context_id = %s AND p.resource_link_id = %s "
                "AND l.removed_at IS NULL",
                (who.iss, who.context_id, who.resource_link_id),
            ).fetchone()
        return None if row is None else str(row[0])

    def set(self, who: Principal, lesson_id: str) -> bool:
        # One statement: the row is written only for a ready lesson of the course of the launch.
        with self._connect() as db:
            done = db.execute(
                "INSERT INTO video.placement "
                "(iss, lti_context_id, resource_link_id, lesson, set_by_sub) "
                "SELECT iss, lti_context_id, %s, id, %s FROM video.lesson "
                "WHERE iss = %s AND lti_context_id = %s AND id = %s AND removed_at IS NULL "
                "AND state = 'ready' "
                "ON CONFLICT (iss, lti_context_id, resource_link_id) DO UPDATE SET "
                "lesson = EXCLUDED.lesson, set_by_sub = EXCLUDED.set_by_sub, set_at = now()",
                (who.resource_link_id, who.sub, who.iss, who.context_id, lesson_id),
            )
            return bool(done.rowcount == 1)


@dataclass(frozen=True)
class PlacementParts:
    placements: Placements


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def add_placement_routes(
    app: FastAPI, sessions: SessionSource, parts: PlacementParts, *, base_url: str
) -> None:
    """`AccessRefused` is answered by the handler `add_status_routes` registers."""

    def principal(request: Request) -> Principal:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        who = sessions.session(cookie)
        request.state.principal = who
        return who

    def refused(who: Principal, roles: frozenset[str]) -> JSONResponse | None:
        if who.role not in roles:
            return _answer(403, "not_allowed", messages.NOT_ALLOWED)
        if who.resource_link_id is None:
            return _answer(409, "no_placement", player_messages.NO_PLACEMENT)
        return None

    router = APIRouter()

    @router.get("/placement")
    def read(who: Principal = Depends(principal)) -> Any:
        if (no := refused(who, ROLES)) is not None:
            return no
        body = {"lesson": parts.placements.get(who), "can_set": who.role == "mentor"}
        return JSONResponse(body, headers=NO_STORE)

    @router.put("/placement")
    async def choose(request: Request, who: Principal = Depends(principal)) -> Any:
        if (no := refused(who, frozenset({"mentor"}))) is not None:
            return no
        if not csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            return _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        try:
            body = await request.json()
            lesson = str(uuid.UUID(body["lesson"]))
        except (ValueError, KeyError, TypeError, AttributeError):
            return _answer(422, "form", player_messages.BAD_PLACEMENT)
        if not parts.placements.set(who, lesson):
            return _answer(404, "lesson_not_found", player_messages.BAD_PLACEMENT)
        return JSONResponse({"lesson": lesson, "can_set": True}, headers=NO_STORE)

    app.include_router(router)

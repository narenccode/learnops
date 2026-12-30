"""`GET /lessons/{id}/player` (design section 6). Added only when FEATURE_PLAYER is on."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource

from media_paths.signing import MediaSigner, MediaSigningConfigError, NoneSigner
from media_storage.base import MediaStore, StorageError
from media_storage.config import StorageConfigError
from video import messages
from video.player import messages as player_messages
from video.player.core import Unplayable, build_player, read_transcript
from video.player.repository import PlayerRepository, PlayerRow

NO_STORE = {"Cache-Control": "no-store"}
# Learner access is a later pull request (design 3.7, gate 1): refused here too, not only by the session.
ROLES = frozenset({"mentor", "administrator"})

log = logging.getLogger("video.player")


@dataclass(frozen=True)
class PlayerParts:
    repository: PlayerRepository
    store: Callable[[], MediaStore]
    signer: Callable[[], MediaSigner]
    ttl_s: int = 3600  # MEDIA_URL_TTL_S
    hosts: frozenset[str] = frozenset()  # PLAYER_ACTIVITY_HOSTS


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def add_player_routes(
    app: FastAPI, sessions: SessionSource, parts: PlayerParts
) -> None:
    """`AccessRefused` is answered by the handler `add_status_routes` registers."""

    def principal(request: Request) -> Principal:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        who = sessions.session(cookie)
        request.state.principal = who
        return who

    router = APIRouter()

    def ready_lesson(who: Principal, lesson_id: str) -> PlayerRow | JSONResponse:
        """The lesson's row, or why this person cannot have it."""
        if who.role not in ROLES:
            return _answer(403, "not_allowed", messages.NOT_ALLOWED)
        try:
            known = str(uuid.UUID(lesson_id)) == lesson_id
        except ValueError:
            known = False
        row = parts.repository.find(who, lesson_id) if known else None
        if row is None:
            return _answer(404, "lesson_not_found", messages.LESSON_NOT_FOUND)
        if row.state != "ready":
            return _answer(409, "not_ready", player_messages.NOT_READY)
        return row

    @router.get("/lessons/{lesson_id}/player/transcript")
    def transcript(lesson_id: str, who: Principal = Depends(principal)) -> Any:
        row = ready_lesson(who, lesson_id)
        if isinstance(row, JSONResponse):
            return row
        try:
            segments = read_transcript(parts.store(), row.folder)
        except (StorageConfigError, StorageError, OSError):
            log.warning("player.media_unavailable", extra={"action": "lesson.player"})
            return _answer(503, "media_unavailable", player_messages.MEDIA_UNAVAILABLE)
        if not segments:
            return _answer(404, "no_transcript", player_messages.NO_TRANSCRIPT)
        body = {"segments": [s.model_dump() for s in segments]}
        return JSONResponse(body, headers=NO_STORE)

    @router.get("/lessons/{lesson_id}/activities/{ref}")
    def activity(lesson_id: str, ref: str, who: Principal = Depends(principal)) -> Any:
        row = ready_lesson(who, lesson_id)
        if isinstance(row, JSONResponse):
            return row
        # A Moodle idnumber as Video makes them: lowercase letters, digits and single hyphens.
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", ref):
            return _answer(404, "activity_not_found", player_messages.NO_ACTIVITY)
        found = parts.repository.questions(who, lesson_id, ref)
        if found is None:
            url = f"{who.iss.rstrip('/')}/course/view.php?id={who.context_id}"
            return JSONResponse({"kind": "moodle", "url": url}, headers=NO_STORE)
        return JSONResponse({"kind": "quiz", "questions": found}, headers=NO_STORE)

    @router.get("/lessons/{lesson_id}/player")
    def player(lesson_id: str, who: Principal = Depends(principal)) -> Any:
        row = ready_lesson(who, lesson_id)
        if isinstance(row, JSONResponse):
            return row
        try:
            signer = parts.signer()
            # Taken before signing, so the page is never told a later time than an address has.
            asked_at = datetime.now(UTC)
            found = build_player(
                parts.store(),
                row.folder,
                sign=lambda path: signer.sign(path, parts.ttl_s),
                approved=row.review_state == "approved",
                hosts=parts.hosts,
            )
        except (MediaSigningConfigError, StorageConfigError, StorageError, OSError):
            # Only a fixed event name: the error's text can hold a path or an address.
            log.warning("player.media_unavailable", extra={"action": "lesson.player"})
            return _answer(503, "media_unavailable", player_messages.MEDIA_UNAVAILABLE)
        except (Unplayable, ValueError):
            log.warning("player.unplayable", extra={"action": "lesson.player"})
            return _answer(409, "unplayable", player_messages.UNPLAYABLE)
        if not isinstance(signer, NoneSigner):  # plain addresses do not expire
            expires = asked_at + timedelta(seconds=parts.ttl_s)
            found.urls_expire_at = expires.isoformat(timespec="seconds")
        return JSONResponse(found.model_dump(), headers=NO_STORE)

    app.include_router(router)

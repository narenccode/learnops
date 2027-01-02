"""Watched time ranges of one person (FR-X-13, part; design 3.6 and 5). Each person reads and writes
only their own. Added only when FEATURE_PLAYER and FEATURE_PLAYER_PROGRESS are on."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token
from video import messages
from video.player import messages as player_messages

NO_STORE = {"Cache-Control": "no-store"}
# Learner access waits for gate 1 (design 3.7).
ROLES = frozenset({"mentor", "administrator"})
MAX_SECONDS = 24 * 3600
MAX_RANGES = 2000
MAX_ORDER = 2**53  # what a browser number holds exactly

Range = tuple[float, float]


def merge(*lists: Iterable[Range]) -> list[Range]:
    """The union of the ranges, in order; empty ranges are dropped."""
    joined: list[Range] = []
    for start, end in sorted(r for ranges in lists for r in ranges):
        if end <= start:
            continue
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], end))
        else:
            joined.append((start, end))
    return joined


class TooManyRanges(Exception):
    """More separate ranges than are stored: refused, so no watched history is dropped."""


class Progress(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    segments: list[Range] = Field(default_factory=list, max_length=MAX_RANGES)
    position_s: float = Field(default=0, ge=0, le=MAX_SECONDS)
    mode: Literal["dual", "side", "pip", "pipSwapped", "camera", "slides"] | None = None
    # The page's own count of its saves, higher for a later one, and a random name for the page that
    # sent it. The pair decides which save is newest: a save whose pair is not higher than the stored
    # one is a late arrival and leaves the position and layout alone. The name breaks a tie between
    # two tabs that counted the same, so the outcome does not depend on which arrives first.
    order: int | None = Field(
        default=None, ge=0, le=MAX_ORDER, strict=True, exclude=True
    )
    writer: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,36}$", exclude=True)

    @model_validator(mode="after")
    def _ranges_make_sense(self) -> Progress:
        if not all(0 <= start <= end <= MAX_SECONDS for start, end in self.segments):
            raise ValueError("a range is out of bounds")
        return self


class Answer(BaseModel):
    """The option chosen for each question of one checkpoint, in order."""

    model_config = ConfigDict(extra="forbid", strict=True)

    answers: list[str] = Field(min_length=1, max_length=50)


class ProgressStore(Protocol):
    def answered(self, who: Principal, lesson_id: str) -> list[str] | None:
        """The cues this person has answered; None when the lesson is not this course's."""

    def answer(
        self, who: Principal, lesson_id: str, ref: str, chosen: list[str]
    ) -> bool | None:
        """Keep this person's latest answer; None when this course has no approved checkpoint
        `ref` in the lesson, False when an answer is not one of the options."""

    def read(self, who: Principal, lesson_id: str) -> Progress | None:
        """This person's progress (empty when none); None when the lesson is not this course's."""

    def save(self, who: Principal, lesson_id: str, sent: Progress) -> Progress | None:
        """Add the ranges to the stored ones; None when the lesson is not this course's. Raises
        `TooManyRanges`, storing nothing, when the union would not fit."""


class PostgresProgress:
    """`connect` opens an autocommit connection; one is used per call."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    def _known(self, db: Any, who: Principal, lesson_id: str) -> bool:
        row = db.execute(
            "SELECT 1 FROM video.lesson WHERE iss = %s AND lti_context_id = %s AND id = %s "
            "AND removed_at IS NULL",
            (who.iss, who.context_id, lesson_id),
        ).fetchone()
        return row is not None

    def _row(self, db: Any, who: Principal, lesson_id: str, lock: str = "") -> Progress:
        row = db.execute(
            "SELECT segments, position_s, mode, position_order, position_writer "  # noqa: S608
            "FROM video.watch "
            f"WHERE lesson = %s AND iss = %s AND sub = %s {lock}",
            (lesson_id, who.iss, who.sub),
        ).fetchone()
        if row is None:
            return Progress()
        return Progress(
            segments=row[0], position_s=row[1], mode=row[2], order=row[3], writer=row[4]
        )

    def answer(
        self, who: Principal, lesson_id: str, ref: str, chosen: list[str]
    ) -> bool | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT c.questions FROM video.checkpoint c "
                "JOIN video.lesson l ON l.id = c.lesson_id "
                "WHERE l.iss = %s AND l.lti_context_id = %s AND l.id = %s "
                "AND l.removed_at IS NULL AND c.idnumber = %s AND c.state = 'approved'",
                (who.iss, who.context_id, lesson_id, ref),
            ).fetchone()
            if row is None or not row[0]:
                return None
            options = [[q["correct_answer"], *q["distractors"]] for q in row[0]]
            if len(chosen) != len(options) or any(
                c not in o for c, o in zip(chosen, options, strict=True)
            ):
                return False
            # One row for each person and cue: answering again replaces it. Nothing is graded.
            db.execute(
                "INSERT INTO video.cue_response (lesson, iss, sub, cue_ref, result) "
                "VALUES (%s, %s, %s, %s, %s::jsonb) "
                "ON CONFLICT (lesson, iss, sub, cue_ref) DO UPDATE SET "
                "result = EXCLUDED.result, answered_at = now()",
                (lesson_id, who.iss, who.sub, ref, json.dumps({"chosen": chosen})),
            )
            return True

    def answered(self, who: Principal, lesson_id: str) -> list[str] | None:
        with self._connect() as db:
            if not self._known(db, who, lesson_id):
                return None
            rows = db.execute(
                "SELECT cue_ref FROM video.cue_response "
                "WHERE lesson = %s AND iss = %s AND sub = %s ORDER BY cue_ref",
                (lesson_id, who.iss, who.sub),
            ).fetchall()
        return [row[0] for row in rows]

    def read(self, who: Principal, lesson_id: str) -> Progress | None:
        with self._connect() as db:
            if not self._known(db, who, lesson_id):
                return None
            return self._row(db, who, lesson_id)

    def save(self, who: Principal, lesson_id: str, sent: Progress) -> Progress | None:
        key = (lesson_id, who.iss, who.sub)
        with self._connect() as db, db.transaction():
            if not self._known(db, who, lesson_id):
                return None
            db.execute(
                "INSERT INTO video.watch (lesson, iss, sub) VALUES (%s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                key,
            )
            # Locked, so that two tabs saving at once do not lose each other's ranges.
            stored = self._row(db, who, lesson_id, "FOR UPDATE")
            late = (
                sent.order is not None
                and stored.order is not None
                and (sent.order, sent.writer or "")
                <= (stored.order, stored.writer or "")
            )
            union = merge(stored.segments, sent.segments)
            if len(union) > MAX_RANGES:
                raise TooManyRanges  # leaves the transaction, so nothing changes
            # The ranges are always joined; the position and layout only by the newest save.
            newest = stored if late or sent.order is None else sent
            saved = Progress(
                order=newest.order,
                writer=newest.writer,
                segments=union,
                position_s=stored.position_s if late else sent.position_s,
                mode=stored.mode if late else (sent.mode or stored.mode),
            )
            db.execute(
                "UPDATE video.watch SET segments = %s::jsonb, position_s = %s, mode = %s, "
                "position_order = %s, position_writer = %s, updated_at = now() "
                "WHERE lesson = %s AND iss = %s AND sub = %s",
                (
                    json.dumps(saved.segments),
                    saved.position_s,
                    saved.mode,
                    saved.order,
                    saved.writer,
                    *key,
                ),
            )
            return saved


@dataclass(frozen=True)
class ProgressParts:
    store: ProgressStore


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def add_progress_routes(
    app: FastAPI, sessions: SessionSource, parts: ProgressParts, *, base_url: str
) -> None:
    """`AccessRefused` is answered by the handler `add_status_routes` registers."""

    def principal(request: Request) -> Principal:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        who = sessions.session(cookie)
        request.state.principal = who
        return who

    def known(lesson_id: str) -> bool:
        try:
            return str(uuid.UUID(lesson_id)) == lesson_id
        except ValueError:
            return False

    def answer(found: Progress | None) -> JSONResponse:
        if found is None:
            return _answer(404, "lesson_not_found", messages.LESSON_NOT_FOUND)
        body = found.model_dump(mode="json")
        # The page counts on from the stored order, so a device with a slow clock is not ignored.
        if found.order is not None:
            body["order"] = found.order
        return JSONResponse(body, headers=NO_STORE)

    router = APIRouter()

    @router.get("/lessons/{lesson_id}/progress")
    def read(lesson_id: str, who: Principal = Depends(principal)) -> Any:
        if who.role not in ROLES:
            return _answer(403, "not_allowed", messages.NOT_ALLOWED)
        return answer(parts.store.read(who, lesson_id) if known(lesson_id) else None)

    @router.put("/lessons/{lesson_id}/progress")
    async def save(
        lesson_id: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if who.role not in ROLES:
            return _answer(403, "not_allowed", messages.NOT_ALLOWED)
        if not csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            return _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        try:
            sent = Progress.model_validate(await request.json())
        except (ValidationError, ValueError, RecursionError):
            return _answer(422, "form", player_messages.BAD_PROGRESS)
        try:
            found = parts.store.save(who, lesson_id, sent) if known(lesson_id) else None
        except TooManyRanges:
            return _answer(409, "too_many_ranges", player_messages.TOO_MANY_RANGES)
        return answer(found)

    @router.get("/lessons/{lesson_id}/answers")
    def finished(lesson_id: str, who: Principal = Depends(principal)) -> Any:
        if who.role not in ROLES:
            return _answer(403, "not_allowed", messages.NOT_ALLOWED)
        found = parts.store.answered(who, lesson_id) if known(lesson_id) else None
        if found is None:
            return _answer(404, "lesson_not_found", messages.LESSON_NOT_FOUND)
        return JSONResponse({"answered": found}, headers=NO_STORE)

    @router.post("/lessons/{lesson_id}/activities/{ref}")
    async def record(
        lesson_id: str, ref: str, request: Request, who: Principal = Depends(principal)
    ) -> Any:
        if who.role not in ROLES:
            return _answer(403, "not_allowed", messages.NOT_ALLOWED)
        if not csrf_ok(
            expected=csrf_token(request.cookies.get(SESSION_COOKIE, "")),
            header=request.headers.get(CSRF_HEADER),
            origin=request.headers.get("Origin"),
            base_url=base_url,
        ):
            return _answer(403, "not_from_the_page", messages.NOT_FROM_THE_PAGE)
        try:
            sent = Answer.model_validate(await request.json())
        except (ValidationError, ValueError, RecursionError):
            return _answer(422, "form", player_messages.BAD_ANSWER)
        found = None
        if known(lesson_id) and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", ref):
            found = parts.store.answer(who, lesson_id, ref, sent.answers)
        if found is None:
            return _answer(404, "activity_not_found", player_messages.NO_ACTIVITY)
        if not found:
            return _answer(422, "form", player_messages.BAD_ANSWER)
        return JSONResponse({"saved": True}, headers=NO_STORE)

    app.include_router(router)

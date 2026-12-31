"""The one query of the player, bound to the platform and course of the launch (SEC-02)."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from gateway_session import Principal


@dataclass(frozen=True)
class PlayerRow:
    folder: str  # courses/<course>/<lesson>, relative (C-08)
    state: str
    review_state: str


class PlayerRepository(Protocol):
    def find(self, who: Principal, lesson_id: str) -> PlayerRow | None: ...

    def questions(
        self, who: Principal, lesson_id: str, ref: str
    ) -> list[dict[str, Any]] | None:
        """The approved checkpoint questions of one cue; None when there are none. The caller has
        already checked that the lesson belongs to the person's course."""


class PostgresPlayer:
    """`connect` opens an autocommit connection; one is used per call."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    def find(self, who: Principal, lesson_id: str) -> PlayerRow | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT course_slug, lesson_id, state, review_state FROM video.lesson "
                "WHERE iss = %s AND lti_context_id = %s AND id = %s AND removed_at IS NULL",
                (who.iss, who.context_id, lesson_id),
            ).fetchone()
        if row is None:
            return None
        return PlayerRow(f"courses/{row[0]}/{row[1]}", row[2], row[3])

    def questions(
        self, who: Principal, lesson_id: str, ref: str
    ) -> list[dict[str, Any]] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT c.questions FROM video.checkpoint c "
                "JOIN video.lesson l ON l.id = c.lesson_id "
                "WHERE l.iss = %s AND l.lti_context_id = %s AND l.id = %s "
                "AND c.idnumber = %s AND c.state = 'approved'",
                (who.iss, who.context_id, lesson_id, ref),
            ).fetchone()
        return None if row is None or not row[0] else list(row[0])

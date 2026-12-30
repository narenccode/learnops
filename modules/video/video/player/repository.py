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

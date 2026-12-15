"""The queries behind `POST /lessons`: the course's name from `shared.course_link`, and the new lesson."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any

from gateway_session import Principal

from video.lessons.create import create_lesson
from video.lessons.names import LessonNames


class PostgresLessonForm:
    """`connect` opens an autocommit connection; one is used per call."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    def course_shortname(self, who: Principal) -> str | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT course_shortname FROM shared.course_link WHERE iss = %s AND lti_context_id = %s",
                (who.iss, who.context_id),
            ).fetchone()
        return row[0] if row and row[0] else None

    def create(self, who: Principal, names: LessonNames) -> str:
        with self._connect() as db:
            return create_lesson(
                db, names, iss=who.iss, context_id=who.context_id, user=who.sub
            )

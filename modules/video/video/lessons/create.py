"""Record a new upload lesson and its audit entry in one transaction (FR-V-02, OPS-06)."""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any, Protocol

from audit_log import AuditEntry, record

from video.lessons import messages
from video.lessons.names import FormError, LessonNames

_INSERT = (
    "INSERT INTO video.lesson "
    "(course_slug, lesson_id, lti_context_id, iss, title, kind, state, created_by_sub) "
    "VALUES (%s, %s, %s, %s, %s, 'upload', 'uploading', %s) "
    "ON CONFLICT (course_slug, lesson_id) DO NOTHING RETURNING id"
)


class Database(Protocol):
    def execute(self, query: str, params: Any = None) -> Any: ...

    def transaction(self) -> AbstractContextManager[Any]: ...


def create_lesson(
    database: Database,
    names: LessonNames,
    *,
    course_slug: str,
    iss: str,
    context_id: str,
    user: str,
) -> str:
    """The new lesson's id. `iss`, `context_id` and `user` must come from a checked LTI session,
    never from the form."""
    with database.transaction():
        row = database.execute(
            _INSERT,
            (course_slug, names.lesson_id, context_id, iss, names.title, user),
        ).fetchone()
        if row is None:
            raise FormError(messages.LESSON_EXISTS)
        lesson = str(row[0])
        record(
            database,
            AuditEntry(
                module="video",
                actor=user,
                action="lesson.create",
                iss=iss,
                lti_context_id=context_id,
                object_ids={"lesson": lesson},
            ),
        )
    return lesson

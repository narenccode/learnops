"""The retention queries on `video.lesson` and `video.upload`, and their audit entries."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from typing import Any, Final, Protocol

from audit_log import AuditEntry, record

ABANDONED_DAYS: Final = (
    30  # design section 9: an unfinished upload, from its last activity
)
ACTOR: Final = "system:video-retention"
REMOVE_ACTOR: Final = "system:video-remove"
TRASH_DAYS: Final = 30  # a removed lesson can be restored this long (design section 6)

_LESSON_COLUMNS = "l.id, l.course_slug, l.lesson_id, l.iss, l.lti_context_id"
# A lesson with a waiting or running job still needs its files.
_IDLE = (
    "NOT EXISTS (SELECT 1 FROM video.job j WHERE j.lesson_id = l.id "
    "AND j.state IN ('queued', 'running'))"
)
_STALE = "u.state IN ('in_progress', 'aborted') AND u.last_activity_at < now() - make_interval(days => %s)"


@dataclass(frozen=True)
class Lesson:
    id: str
    course_slug: str
    lesson_id: str
    iss: str
    context_id: str
    restorable: bool = True  # removed less than TRASH_DAYS ago

    @property
    def folder(self) -> str:
        return f"courses/{self.course_slug}/{self.lesson_id}"


@dataclass(frozen=True)
class RawFiles:
    lesson: Lesson
    keys: tuple[str, ...]


@dataclass(frozen=True)
class Upload:
    id: str
    lesson_id: str
    key: str
    iss: str
    context_id: str


class Repository(Protocol):
    def due_raw(self, days: int) -> list[RawFiles]: ...

    def stale_uploads(self) -> list[Upload]: ...

    def old_lessons(self, days: int) -> list[Lesson]: ...

    def removed_lesson(self, course_slug: str, lesson_id: str) -> Lesson | None: ...

    def lesson(self, course_slug: str, lesson_id: str) -> Lesson | None: ...

    def is_busy(self, lesson: str) -> bool: ...

    def expired_lessons(self) -> list[Lesson]: ...

    def claim_expired(self, lesson: str) -> bool: ...

    def mark_raw_deleted(self, lesson: str) -> bool: ...

    def delete_upload(self, upload: str) -> bool: ...

    def mark_removed(self, lesson: str) -> bool: ...

    def mark_restored(self, lesson: str) -> bool: ...

    def record(
        self, action: str, iss: str, context_id: str, ids: dict[str, Any]
    ) -> None: ...

    def transaction(self) -> AbstractContextManager[Any]: ...

    def close(self) -> None: ...


def _lesson(row: Any) -> Lesson:
    return Lesson(str(row[0]), row[1], row[2], row[3], row[4])


class PostgresRepository:
    """Takes an autocommit psycopg connection. Each `mark_` checks again that the row is still due."""

    def __init__(self, connection: Any, actor: str = ACTOR) -> None:
        self._db = connection
        self._actor = actor

    def _rows(self, query: str, params: tuple[Any, ...]) -> list[Any]:
        return list(self._db.execute(query, params).fetchall())

    def _changed(self, query: str, params: tuple[Any, ...]) -> bool:
        return self._db.execute(query, params).fetchone() is not None

    def _lock(self, lesson: str) -> None:
        """Wait for the row first, in its own statement: a job check inside the UPDATE is made before
        any wait, so it would miss a job queued by the transaction that held the row."""
        self._db.execute(
            "SELECT id FROM video.lesson WHERE id = %s FOR UPDATE", (lesson,)
        )

    def due_raw(self, days: int) -> list[RawFiles]:
        rows = self._rows(
            f"SELECT {_LESSON_COLUMNS}, u.storage_key FROM video.lesson l "  # noqa: S608
            "JOIN video.upload u ON u.lesson_id = l.id WHERE l.state = 'ready' "
            "AND l.ready_at < now() - make_interval(days => %s) AND l.raw_deleted_at IS NULL "
            f"AND {_IDLE} ORDER BY l.course_slug, l.lesson_id, u.storage_key",
            (days,),
        )
        files: dict[Lesson, list[str]] = {}
        for row in rows:
            files.setdefault(_lesson(row), []).append(row[5])
        return [RawFiles(lesson, tuple(keys)) for lesson, keys in files.items()]

    def stale_uploads(self) -> list[Upload]:
        rows = self._rows(
            "SELECT u.id, u.lesson_id, u.storage_key, u.iss, u.lti_context_id "  # noqa: S608
            f"FROM video.upload u WHERE {_STALE} ORDER BY u.created_at",
            (ABANDONED_DAYS,),
        )
        return [Upload(str(r[0]), str(r[1]), r[2], r[3], r[4]) for r in rows]

    def old_lessons(self, days: int) -> list[Lesson]:
        rows = self._rows(
            f"SELECT {_LESSON_COLUMNS} FROM video.lesson l WHERE l.state = 'ready' "  # noqa: S608
            "AND l.removed_at IS NULL AND l.ready_at < now() - make_interval(days => %s) "
            f"AND {_IDLE} ORDER BY l.course_slug, l.lesson_id",
            (days,),
        )
        return [_lesson(row) for row in rows]

    def removed_lesson(self, course_slug: str, lesson_id: str) -> Lesson | None:
        rows = self._rows(
            f"SELECT {_LESSON_COLUMNS}, l.removed_at > now() - make_interval(days => %s) "  # noqa: S608
            "FROM video.lesson l WHERE l.course_slug = %s AND l.lesson_id = %s "
            "AND l.removed_at IS NOT NULL",
            (TRASH_DAYS, course_slug, lesson_id),
        )
        return replace(_lesson(rows[0]), restorable=rows[0][5]) if rows else None

    def lesson(self, course_slug: str, lesson_id: str) -> Lesson | None:
        rows = self._rows(
            f"SELECT {_LESSON_COLUMNS} FROM video.lesson l WHERE l.course_slug = %s "  # noqa: S608
            "AND l.lesson_id = %s AND l.removed_at IS NULL",
            (course_slug, lesson_id),
        )
        return _lesson(rows[0]) if rows else None

    def is_busy(self, lesson: str) -> bool:
        return self._changed(
            f"SELECT 1 FROM video.lesson l WHERE l.id = %s AND NOT {_IDLE}",  # noqa: S608
            (lesson,),
        )

    def expired_lessons(self) -> list[Lesson]:
        rows = self._rows(
            f"SELECT {_LESSON_COLUMNS} FROM video.lesson l "  # noqa: S608
            "WHERE l.removed_at < now() - make_interval(days => %s) "
            "ORDER BY l.course_slug, l.lesson_id",
            (TRASH_DAYS,),
        )
        return [_lesson(row) for row in rows]

    def claim_expired(self, lesson: str) -> bool:
        """Lock the row so it cannot be restored while its files are deleted."""
        claimed = self._changed(
            "SELECT id FROM video.lesson WHERE id = %s "
            "AND removed_at < now() - make_interval(days => %s) FOR UPDATE",
            (lesson, TRASH_DAYS),
        )
        if claimed:  # watch progress and cue answers go when the lesson goes for good
            self._db.execute("DELETE FROM video.watch WHERE lesson = %s", (lesson,))
            self._db.execute(
                "DELETE FROM video.cue_response WHERE lesson = %s", (lesson,)
            )
        return claimed

    def mark_raw_deleted(self, lesson: str) -> bool:
        self._lock(lesson)
        done = self._changed(
            "UPDATE video.lesson l SET raw_deleted_at = now() WHERE l.id = %s "  # noqa: S608
            f"AND l.raw_deleted_at IS NULL AND {_IDLE} RETURNING l.id",
            (lesson,),
        )
        if done:  # the uploader's identity is kept only as long as the raw file (design section 9)
            self._db.execute(
                "UPDATE video.upload SET uploaded_by_sub = NULL WHERE lesson_id = %s",
                (lesson,),
            )
        return done

    def delete_upload(self, upload: str) -> bool:
        return self._changed(
            f"DELETE FROM video.upload u WHERE u.id = %s AND {_STALE} RETURNING u.id",  # noqa: S608
            (upload, ABANDONED_DAYS),
        )

    def mark_removed(self, lesson: str) -> bool:
        self._lock(lesson)
        return self._changed(
            "UPDATE video.lesson l SET removed_at = now() WHERE l.id = %s "  # noqa: S608
            f"AND l.removed_at IS NULL AND {_IDLE} RETURNING l.id",
            (lesson,),
        )

    def mark_restored(self, lesson: str) -> bool:
        return self._changed(
            # Checked again here: the 30 days may have ended since the lesson was looked up.
            "UPDATE video.lesson SET removed_at = NULL WHERE id = %s "
            "AND removed_at > now() - make_interval(days => %s) RETURNING id",
            (lesson, TRASH_DAYS),
        )

    def record(
        self, action: str, iss: str, context_id: str, ids: dict[str, Any]
    ) -> None:
        record(
            self._db,
            AuditEntry(
                module="video",
                actor=self._actor,
                action=action,
                iss=iss,
                lti_context_id=context_id,
                object_ids=ids,
            ),
        )

    def transaction(self) -> AbstractContextManager[Any]:
        transaction: AbstractContextManager[Any] = self._db.transaction()
        return transaction

    def close(self) -> None:
        self._db.close()

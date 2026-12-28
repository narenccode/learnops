"""The upload queries on `video.upload`, `video.lesson` and `video.job` (FR-V-01, FR-V-02, OPS-06)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any, Protocol

from audit_log import AuditEntry, record
from gateway_session import Principal

from video.manifest.step import PIPELINE_VERSION
from video.reprocess.repository import MAX_ATTEMPTS
from video.uploads.access import LessonRef, UploadRef

TEMP_PREFIX = "tus/"  # where tusd puts a file until the hook has checked it


class Uploads(Protocol):
    def lesson(self, lesson_id: str) -> LessonRef | None: ...

    def by_tus(self, tus_id: str) -> UploadRef | None: ...

    def start(
        self, who: Principal, lesson_id: str, role: str, size: int, tus_id: str
    ) -> bool:
        """Record a new upload. False if the lesson is not waiting for a file or has that file."""
        ...

    def touch(self, tus_id: str, offset: int) -> None: ...

    def finish(self, tus_id: str, key: str) -> bool: ...

    def file_owned(self, key: str, except_tus: str) -> bool:
        """True if another upload has COMPLETED with this raw key. An upload merely in progress owns nothing
        yet: it has not recorded a file, and a stopped upload's file must not outlive it because of it."""
        ...

    def abort(self, tus_id: str) -> None: ...


def _audit(db: Any, action: str, iss: str, context: str, sub: str, **ids: str) -> None:
    record(
        db,
        AuditEntry(
            module="video",
            actor=sub,
            action=action,
            iss=iss,
            lti_context_id=context,
            object_ids=ids,
        ),
    )


class PostgresUploads:
    """`connect` opens an autocommit connection; one is used per call."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    def lesson(self, lesson_id: str) -> LessonRef | None:
        try:
            uuid.UUID(lesson_id)
        except ValueError:
            return None
        with self._connect() as db:
            row = db.execute(
                "SELECT id, iss, lti_context_id, state FROM video.lesson "
                "WHERE id = %s AND removed_at IS NULL",
                (lesson_id,),
            ).fetchone()
        return None if row is None else LessonRef(str(row[0]), row[1], row[2], row[3])

    def by_tus(self, tus_id: str) -> UploadRef | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT id, lesson_id, role, iss, uploaded_by_sub, lti_context_id, state "
                "FROM video.upload WHERE tus_id = %s",
                (tus_id,),
            ).fetchone()
        if row is None:
            return None
        return UploadRef(
            str(row[0]), str(row[1]), row[2], row[3], row[4], row[5], row[6]
        )

    def start(
        self, who: Principal, lesson_id: str, role: str, size: int, tus_id: str
    ) -> bool:
        with self._connect() as db, db.transaction():
            lesson = db.execute(
                "SELECT iss, lti_context_id, state FROM video.lesson WHERE id = %s "
                "AND removed_at IS NULL FOR UPDATE",
                (lesson_id,),
            ).fetchone()
            if lesson is None or lesson[2] != "uploading":
                return False
            taken = db.execute(
                "SELECT 1 FROM video.upload WHERE lesson_id = %s AND role = %s "
                "AND state IN ('in_progress', 'complete')",
                (lesson_id, role),
            ).fetchone()
            if taken is not None:
                return False
            db.execute(
                "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, storage_key, state, "
                "iss, lti_context_id, uploaded_by_sub) VALUES (%s, %s, %s, %s, %s, 'in_progress', "
                "%s, %s, %s)",
                (lesson_id, tus_id, role, size, TEMP_PREFIX + tus_id, lesson[0], lesson[1], who.sub),
            )  # fmt: skip
            _audit(db, "upload.start", lesson[0], lesson[1], who.sub, lesson=lesson_id)
        return True

    def touch(self, tus_id: str, offset: int) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE video.upload SET offset_bytes = LEAST(%s, size_bytes), "
                "last_activity_at = now() WHERE tus_id = %s AND state = 'in_progress'",
                (offset, tus_id),
            )

    def finish(self, tus_id: str, key: str) -> bool:
        """Complete the upload; a finished main file queues the lesson for processing."""
        with self._connect() as db, db.transaction():
            row = db.execute(
                "UPDATE video.upload SET state = 'complete', storage_key = %s, "
                "offset_bytes = size_bytes, completed_at = now(), last_activity_at = now() "
                "WHERE tus_id = %s AND state = 'in_progress' "
                "RETURNING lesson_id, role, iss, lti_context_id, uploaded_by_sub",
                (key, tus_id),
            ).fetchone()
            if row is None:
                return False
            lesson, role, iss, context, sub = row
            if role == "main":
                moved = db.execute(
                    "UPDATE video.lesson SET state = 'queued' WHERE id = %s AND state = 'uploading' "
                    "RETURNING id",
                    (lesson,),
                ).fetchone()
                if moved is not None:
                    db.execute(
                        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
                        "VALUES (%s, 'process', 'queued', %s, %s)",
                        (lesson, PIPELINE_VERSION, MAX_ATTEMPTS),
                    )
            _audit(db, "upload.complete", iss, context, sub or "", lesson=str(lesson))
        return True

    def file_owned(self, key: str, except_tus: str) -> bool:
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM video.upload WHERE storage_key = %s AND tus_id <> %s "
                "AND state = 'complete'",
                (key, except_tus),
            ).fetchone()
        return row is not None

    def abort(self, tus_id: str) -> None:
        with self._connect() as db, db.transaction():
            row = db.execute(
                "UPDATE video.upload SET state = 'aborted' WHERE tus_id = %s "
                "AND state = 'in_progress' RETURNING lesson_id, iss, lti_context_id, uploaded_by_sub",
                (tus_id,),
            ).fetchone()
            if row is not None:
                _audit(
                    db, "upload.abort", row[1], row[2], row[3] or "", lesson=str(row[0])
                )

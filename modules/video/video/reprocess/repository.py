"""The request's SQL: one `reprocess` job and its audit entry, or nothing."""

from __future__ import annotations

from typing import Any

from audit_log import AuditEntry, record

from video.reprocess import messages

ACTOR = "system:video-reprocess"
MAX_ATTEMPTS = 3


class Refused(Exception):
    """The text says why and what to do."""


class PostgresRepository:
    """`db` is an autocommit psycopg connection."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def request(
        self, course: str, lesson_id: str, version: str, *, dry_run: bool
    ) -> None:
        with self._db.transaction():
            row = self._db.execute(
                "SELECT id, iss, lti_context_id, state, raw_deleted_at IS NULL AND EXISTS ("
                "SELECT 1 FROM video.upload u WHERE u.lesson_id = l.id AND u.role = 'main' "
                "AND u.state = 'complete') FROM video.lesson l "
                "WHERE course_slug = %s AND lesson_id = %s AND removed_at IS NULL FOR UPDATE",
                (course, lesson_id),
            ).fetchone()
            if row is None:
                raise Refused(messages.NOT_FOUND)
            lesson, iss, context_id, state, has_source = row
            if state != "ready":
                raise Refused(messages.NOT_READY)
            if not has_source:
                raise Refused(messages.NO_SOURCE)
            busy = self._db.execute(
                "SELECT 1 FROM video.job WHERE lesson_id = %s AND state IN ('queued', 'running')",
                (lesson,),
            ).fetchone()
            if busy:
                raise Refused(messages.BUSY)
            if dry_run:
                return
            # A half-written new version must never be approvable.
            self._db.execute(
                "UPDATE video.lesson SET pending_pipeline_version = NULL WHERE id = %s",
                (lesson,),
            )
            job = self._db.execute(
                "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
                "VALUES (%s, 'reprocess', 'queued', %s, %s) RETURNING id",
                (lesson, version, MAX_ATTEMPTS),
            ).fetchone()[0]
            record(
                self._db,
                AuditEntry(
                    module="video",
                    actor=ACTOR,
                    action="lesson.reprocess",
                    iss=iss,
                    lti_context_id=context_id,
                    object_ids={"job": str(job), "lesson": str(lesson)},
                ),
            )

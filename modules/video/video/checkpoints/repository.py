"""The SQL of the checkpoint drafting command: read a lesson and its rows, save a draft, remove the
rows. Every change writes its audit entry in the same transaction (OPS-06)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from audit_log import AuditEntry, record

ACTOR = "system:video-checkpoints"


class LessonNotEligible(Exception):
    """The lesson is gone, not ready or not approved now, so nothing was written."""


class ChapterApproved(Exception):
    """The chapter is approved, so its row was not changed."""


@dataclass(frozen=True)
class LessonRecord:
    id: str
    iss: str
    lti_context_id: str
    ready: bool  # the lesson finished processing
    approved: bool  # a mentor approved the files now served


@dataclass(frozen=True)
class Row:
    revision: int
    chapter: int
    state: str


class PostgresRepository:
    """`db` is an autocommit psycopg connection."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def lesson(self, course: str, lesson_id: str) -> LessonRecord | None:
        row = self._db.execute(
            "SELECT id, iss, lti_context_id, state = 'ready', review_state = 'approved' "
            "FROM video.lesson WHERE course_slug = %s AND lesson_id = %s AND removed_at IS NULL",
            (course, lesson_id),
        ).fetchone()
        if row is None:
            return None
        return LessonRecord(str(row[0]), row[1], row[2], bool(row[3]), bool(row[4]))

    def rows_of(self, lesson: LessonRecord) -> list[Row]:
        found = self._db.execute(
            "SELECT revision, chapter_number, state FROM video.checkpoint WHERE lesson_id = %s "
            "ORDER BY revision, chapter_number",
            (lesson.id,),
        ).fetchall()
        return [Row(r[0], r[1], r[2]) for r in found]

    def save_draft(
        self,
        lesson: LessonRecord,
        *,
        revision: int,
        chapter: int,
        start: float,
        end: float,
        title: str,
        idnumber: str,
        questions: list[dict[str, Any]],
    ) -> None:
        """Insert the chapter's draft, or replace the one of the same revision. Only drafts are
        written here. The lesson is checked again inside the transaction, under a lock, because it
        may have changed since `lesson()`. An approved row is never touched: the update then changes
        nothing and the caller is told."""
        with self._db.transaction():
            eligible = self._db.execute(
                "SELECT 1 FROM video.lesson WHERE id = %s AND state = 'ready' "
                "AND review_state = 'approved' AND removed_at IS NULL FOR SHARE",
                (lesson.id,),
            ).fetchone()
            if eligible is None:
                raise LessonNotEligible
            saved = self._db.execute(
                "INSERT INTO video.checkpoint (lesson_id, revision, chapter_number, chapter_start, "
                "chapter_end, title, idnumber, questions, state) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, 'draft') "
                "ON CONFLICT (lesson_id, revision, chapter_number) DO UPDATE SET "
                "chapter_start = EXCLUDED.chapter_start, chapter_end = EXCLUDED.chapter_end, "
                "title = EXCLUDED.title, idnumber = EXCLUDED.idnumber, "
                "questions = EXCLUDED.questions, state = 'draft', "
                "approved_by_sub = NULL, approved_at = NULL, updated_at = now() "
                "WHERE video.checkpoint.state <> 'approved' RETURNING id",
                (
                    lesson.id,
                    revision,
                    chapter,
                    start,
                    end,
                    title,
                    idnumber,
                    json.dumps(questions),
                ),
            ).fetchone()
            if saved is None:
                raise ChapterApproved
            self._audit("checkpoint.draft", lesson, {"chapter": str(chapter)})

    def remove(self, lesson: LessonRecord, *, dry_run: bool) -> int:
        with self._db.transaction():
            if dry_run:
                row = self._db.execute(
                    "SELECT count(*) FROM video.checkpoint WHERE lesson_id = %s",
                    (lesson.id,),
                ).fetchone()
                return int(row[0])
            gone = self._db.execute(
                "DELETE FROM video.checkpoint WHERE lesson_id = %s RETURNING id",
                (lesson.id,),
            ).fetchall()
            if gone:
                self._audit("checkpoint.remove", lesson, {"rows": str(len(gone))})
            return len(gone)

    def _audit(self, action: str, lesson: LessonRecord, extra: dict[str, str]) -> None:
        record(
            self._db,
            AuditEntry(
                module="video",
                actor=ACTOR,
                action=action,
                iss=lesson.iss,
                lti_context_id=lesson.lti_context_id,
                object_ids={"lesson": lesson.id, **extra},
            ),
        )

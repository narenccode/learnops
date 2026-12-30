"""The real work behind the checkpoint routes: show the cards, save a mentor's edit, approve, and keep
`cues.json` equal to the approved chapters (FR-V-14, design 15.2 to 15.5).

`connect` opens an autocommit PostgreSQL connection; one is used per call. The course and the folder
come from the lesson's own row, found by id within the session's course, never from the request. A
draft never reaches `cues.json`: the file is built from approved rows only (C-09). Every approve and
edit writes an audit entry (OPS-06) holding no question, title or spoken word.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import Any

from audit_log import AuditEntry, record
from gateway_session import Principal
from media_storage.base import MediaStore, NotFoundError, StorageError

import h5p
from video.checkpoints import cues, download, questions
from video.checkpoints.jobs import queue_drafting
from video.checkpoints.repository import LessonNotEligible
from video.checkpoints import review_messages as messages
from video.review.routes import Refusal

CUES_FILE = "cues.json"
LESSON_FILE = "lesson.json"
CHAPTERS_FILE = "chapters.json"

_LESSON = (
    "SELECT id, course_slug, lesson_id, state = 'ready', review_state = 'approved' "
    "FROM video.lesson WHERE id = %s AND iss = %s AND lti_context_id = %s AND removed_at IS NULL"
)
_ROWS = (
    "SELECT revision, chapter_number, chapter_start, chapter_end, title, idnumber, questions, state "
    "FROM video.checkpoint WHERE lesson_id = %s ORDER BY revision, chapter_number"
)


@dataclass(frozen=True)
class _Lesson:
    id: str
    folder: str
    lesson_id: str
    ready: bool
    approved: bool


@dataclass(frozen=True)
class _Row:
    revision: int
    chapter: int
    start: float
    end: float
    title: str
    idnumber: str
    questions: list[dict[str, Any]]
    state: str


def _current(rows: list[_Row]) -> list[_Row]:
    """The rows of the revision a mentor works on: the newest that is not stale, or else the newest
    of all, which is shown as made for an earlier version."""
    live = [r.revision for r in rows if r.state != "stale"]
    wanted = max(live) if live else max((r.revision for r in rows), default=0)
    return [r for r in rows if r.revision == wanted]


def _card(row: _Row) -> dict[str, Any]:
    return {
        "chapter": row.chapter,
        "title": row.title,
        "start": row.start,
        "end": row.end,
        "state": row.state,
        "questions": row.questions,
    }


def _question(stored: dict[str, Any]) -> h5p.Question:
    """A saved question (the model's form) as the H5P writer takes it."""
    return h5p.Question(
        text=stored["question"],
        correct=stored["correct_answer"],
        distractors=tuple(stored["distractors"]),
        explanation=stored.get("explanation", ""),
    )


@dataclass(frozen=True)
class _Undo:
    """What `cues.json` held before this call wrote it (None: it did not exist)."""

    key: str
    previous: bytes | None


class PostgresCheckpoints:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Any]],
        store: MediaStore | Callable[[], MediaStore],
    ) -> None:
        self._connect = connect
        self._open_store = store
        self._opened: MediaStore | None = None

    @property
    def _store(self) -> MediaStore:
        """Opened on first use, so a service that never touches media does not need the media folder."""
        if self._opened is None:
            opened = self._open_store
            self._opened = opened() if callable(opened) else opened
        return self._opened

    def _lesson(self, db: Any, who: Principal, lesson_id: str) -> _Lesson:
        row = db.execute(_LESSON, (lesson_id, who.iss, who.context_id)).fetchone()
        if row is None:
            raise Refusal(404, "lesson_not_found", messages.NOT_FOUND)
        return _Lesson(
            str(row[0]), f"courses/{row[1]}/{row[2]}", row[2], row[3], row[4]
        )

    def _rows(self, db: Any, lesson: _Lesson) -> list[_Row]:
        found = db.execute(_ROWS, (lesson.id,)).fetchall()
        return [
            _Row(r[0], r[1], r[2], r[3], r[4], r[5], list(r[6]), r[7]) for r in found
        ]

    def cards(self, who: Principal, lesson_id: str) -> dict[str, Any]:
        with self._connect() as db:
            lesson = self._lesson(db, who, lesson_id)
            rows = _current(self._rows(db, lesson))
        return {
            "checkpoints": [_card(r) for r in rows],
            "download": any(r.state == "approved" for r in rows),
        }

    def edit(
        self,
        who: Principal,
        lesson_id: str,
        chapter: int,
        raw_questions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        try:
            cleaned = questions.clean(raw_questions)
        except questions.QuestionError as error:
            raise Refusal(422, "questions", str(error)) from None
        undo: list[_Undo] = []
        with self._file_follows_commit(undo), self._connect() as db, db.transaction():
            lesson = self._lesson(db, who, lesson_id)
            self._lock(db, lesson)
            row = self._row(self._rows(db, lesson), chapter)
            if row.state == "stale":
                raise Refusal(
                    409, "stale", messages.CHAPTER_STALE.format(number=chapter)
                )
            state = "draft" if cleaned else "dropped"
            db.execute(
                "UPDATE video.checkpoint SET questions = %s::jsonb, state = %s, "
                "approved_by_sub = NULL, approved_at = NULL, updated_at = now() "
                "WHERE lesson_id = %s AND revision = %s AND chapter_number = %s",
                (json.dumps(cleaned), state, lesson.id, row.revision, chapter),
            )
            self._audit(db, who, "checkpoint.edit", lesson, {"chapter": str(chapter)})
            # Every edit, not only one of an approved chapter: the file is always rebuilt from the
            # approved rows, which also heals a file whose put-back failed (`_file_follows_commit`).
            self._write_cues(db, lesson, undo)
        return {"chapter": chapter, "state": state}

    def draft(
        self, who: Principal, lesson_id: str, chapter: int | None
    ) -> dict[str, Any]:
        """Queue the drafting of every chapter, or of one. The worker does the model calls, never this
        request (OPS-10). Pressing twice returns the job already waiting."""
        with self._connect() as db:
            lesson = self._lesson(db, who, lesson_id)
            try:
                job = queue_drafting(db, lesson.id, chapter, who.sub)
            except LessonNotEligible:
                raise Refusal(409, "not_ready", messages.NOT_READY_TO_DRAFT) from None
        return {"queued": True, "job": job}

    def approve(
        self, who: Principal, lesson_id: str, chapter: int | None
    ) -> dict[str, Any]:
        undo: list[_Undo] = []
        with self._file_follows_commit(undo), self._connect() as db, db.transaction():
            lesson = self._lesson(db, who, lesson_id)
            self._lock(db, lesson)
            rows = _current(self._rows(db, lesson))
            if chapter is not None:
                row = self._row(rows, chapter)
                if row.state == "stale":
                    raise Refusal(
                        409, "stale", messages.CHAPTER_STALE.format(number=chapter)
                    )
                if row.state == "dropped" or (
                    row.state == "draft" and not row.questions
                ):
                    raise Refusal(
                        409, "dropped", messages.CHAPTER_DROPPED.format(number=chapter)
                    )
                chosen = [row] if row.state == "draft" else []
            else:
                chosen = [r for r in rows if r.state == "draft" and r.questions]
                if not chosen and not any(r.state == "approved" for r in rows):
                    raise Refusal(
                        409, "nothing_to_approve", messages.NOTHING_TO_APPROVE
                    )
            for row in chosen:
                db.execute(
                    "UPDATE video.checkpoint SET state = 'approved', approved_by_sub = %s, "
                    "approved_at = now(), updated_at = now() "
                    "WHERE lesson_id = %s AND revision = %s AND chapter_number = %s "
                    "AND state = 'draft'",
                    (who.sub, lesson.id, row.revision, row.chapter),
                )
            for (
                row
            ) in chosen:  # one entry per chapter: an audit identifier is a single value
                self._audit(
                    db, who, "checkpoint.approve", lesson, {"chapter": str(row.chapter)}
                )
            # Every call: the file always equals the approved rows.
            self._write_cues(db, lesson, undo)
        return {"approved": [r.chapter for r in chosen]}

    @contextmanager
    def _file_follows_commit(self, undo: list[_Undo]) -> Iterator[None]:
        """The database and `cues.json` cannot share a transaction. The file is written inside it, so a
        file that fails rolls the database back; if anything fails after the file was written (the
        commit itself, say), the old file is put back, so it never shows cues for approvals that did
        not commit. If even that fails, the next approval or edit rewrites the whole file from the
        database (every call does), so the two meet again without a manual step."""
        try:
            yield
        except BaseException:
            for item in reversed(undo):
                try:
                    if item.previous is None:
                        self._store.delete(item.key)
                    else:
                        self._store.put_bytes(item.key, item.previous)
                except Exception:  # noqa: BLE001 - the original error is the one to report
                    pass
            raise

    def download(self, who: Principal, lesson_id: str) -> bytes:
        """The zip of the `.h5p` files and the `course.yaml` fragment of the approved chapters. Built
        now, never kept (B7 rule R5), so a draft, a dropped or a stale chapter is never in it. The
        titles are the ones in `chapters.json` now, as for the cues."""
        with self._connect() as db, db.transaction():
            lesson = self._lesson(db, who, lesson_id)
            # The same check as an edit or an approve: a lesson whose approval is being taken back (or
            # that was removed) gives nothing, and a change in progress is waited for, not raced.
            self._lock(db, lesson)
            approved = [
                r for r in _current(self._rows(db, lesson)) if r.state == "approved"
            ]
        if not approved:
            raise Refusal(409, "nothing_approved", messages.NOTHING_APPROVED)
        try:
            titles = self._titles(lesson)
            return download.build_download(
                [
                    download.ApprovedQuestions(
                        number=r.chapter,
                        title=titles.get(r.chapter, r.title),
                        idnumber=r.idnumber,
                        questions=tuple(_question(q) for q in r.questions),
                    )
                    for r in approved
                ]
            )
        except download.DownloadError as error:
            raise Refusal(
                409, "download", messages.DOWNLOAD_FAILED.format(detail=error)
            ) from None
        except (StorageError, ValueError, KeyError, TypeError):
            # A file that cannot be read or is not in the expected form: its text is not shown.
            raise Refusal(500, "storage", messages.STORAGE) from None

    def _lock(self, db: Any, lesson: _Lesson) -> None:
        """Serialise approvals and edits of one lesson, and check it is still approved."""
        row = db.execute(
            "SELECT state = 'ready' AND review_state = 'approved' FROM video.lesson "
            "WHERE id = %s AND removed_at IS NULL FOR UPDATE",
            (lesson.id,),
        ).fetchone()
        if row is None or not row[0]:
            raise Refusal(409, "not_approved", messages.NOT_APPROVED)

    @staticmethod
    def _row(rows: list[_Row], chapter: int) -> _Row:
        found = [r for r in _current(rows) if r.chapter == chapter]
        if not found:
            raise Refusal(
                404, "no_such_chapter", messages.NO_SUCH_CHAPTER.format(number=chapter)
            )
        return found[0]

    def _audit(
        self,
        db: Any,
        who: Principal,
        action: str,
        lesson: _Lesson,
        extra: dict[str, str],
    ) -> None:
        record(
            db,
            AuditEntry(
                module="video",
                actor=who.sub,
                action=action,
                iss=who.iss,
                lti_context_id=who.context_id,
                object_ids={"lesson": lesson.id, **extra},
            ),
        )

    def _write_cues(self, db: Any, lesson: _Lesson, undo: list[_Undo]) -> None:
        """Replace `cues.json` in one step with a cue for each approved chapter and nothing else.
        The titles are the ones in `chapters.json` now (design 15.4). Called inside the transaction,
        so a file that cannot be written rolls the approval back. The reverse, a commit that fails after
        the file was written, is handled by `_file_follows_commit`."""
        approved = [
            r for r in _current(self._rows(db, lesson)) if r.state == "approved"
        ]
        try:
            titles = self._titles(lesson)
            duration = self._duration(lesson)
            built = cues.build_cues(
                [
                    cues.ApprovedChapter(
                        number=r.chapter,
                        title=titles.get(r.chapter, r.title),
                        end=r.end,
                        idnumber=r.idnumber,
                    )
                    for r in approved
                ],
                duration_s=duration,
            )
            key = f"{lesson.folder}/{CUES_FILE}"
            try:
                previous: bytes | None = self._store.read_bytes(key)
            except NotFoundError:
                previous = None
            # Noted before the write: a write that stops half way is put back too.
            undo.append(_Undo(key, previous))
            self._store.put_bytes(
                key,
                json.dumps(built, indent=2, ensure_ascii=False).encode("utf-8"),
            )
        except cues.CueError as error:
            raise Refusal(
                409, "cues", messages.CUES_FAILED.format(detail=error)
            ) from None
        except (StorageError, ValueError, KeyError, TypeError):
            # A file that cannot be read or is not in the expected form: its text is not shown.
            raise Refusal(500, "storage", messages.STORAGE) from None

    def _titles(self, lesson: _Lesson) -> dict[int, str]:
        try:
            document = json.loads(
                self._store.read_bytes(f"{lesson.folder}/{CHAPTERS_FILE}")
            )
        except NotFoundError:
            return {}
        ordered = sorted(document, key=lambda c: (c["start"], c["end"]))
        return {n: str(c["title"]) for n, c in enumerate(ordered, start=1)}

    def _duration(self, lesson: _Lesson) -> float:
        manifest = json.loads(self._store.read_bytes(f"{lesson.folder}/{LESSON_FILE}"))
        return float(manifest["duration_s"])

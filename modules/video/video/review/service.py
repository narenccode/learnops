"""The real work behind the review routes: the existing cores, called for one checked session.

`connect` opens an autocommit PostgreSQL connection; one is used per call. Nothing here reads the course
or the folder from the request: both come from the lesson's own row, found by id within the session's
course.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any

from gateway_session import Principal

from media_storage.base import MediaStore, StorageError
from video.approval import core as approval
from video.approval import messages as approval_messages
from video.chapters import step as chapter_step
from video.chapters import titles as chapter_titles
from video.reprocess import messages as reprocess_messages
from video.reprocess.repository import PostgresRepository
from video.reprocess.repository import Refused as ReprocessRefused
from video.review import messages
from video.review.routes import Refusal
from video.manifest.step import PIPELINE_VERSION
from video.snippet import core as snippet
from video.snippet import messages as snippet_messages

_FIND = (
    "SELECT course_slug, lesson_id FROM video.lesson "
    "WHERE id = %s AND iss = %s AND lti_context_id = %s AND removed_at IS NULL"
)


class PostgresReview:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Any]],
        store: MediaStore | Callable[[], MediaStore],
        media_base_url: str,
    ) -> None:
        self._connect = connect
        self._open_store = store
        self._opened: MediaStore | None = None
        self._base = media_base_url

    @property
    def _store(self) -> MediaStore:
        """Opened on first use, so a service that never touches media does not need the media folder."""
        if self._opened is None:
            opened = self._open_store
            self._opened = opened() if callable(opened) else opened
        return self._opened

    def _lesson(self, db: Any, who: Principal, lesson_id: str) -> tuple[str, str]:
        row = db.execute(_FIND, (lesson_id, who.iss, who.context_id)).fetchone()
        if row is None:
            raise Refusal(404, "lesson_not_found", approval_messages.NOT_FOUND)
        return row[0], row[1]

    def edit_titles(self, who: Principal, lesson_id: str, titles: list[str]) -> int:
        with self._connect() as db:
            course, lesson = self._lesson(db, who, lesson_id)
            try:
                return chapter_titles.edit_titles(
                    self._store,
                    db,
                    f"courses/{course}/{lesson}",
                    titles,
                    iss=who.iss,
                    context_id=who.context_id,
                    user=who.sub,
                    lesson_record=lesson_id,
                    stamp=datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
                )
            except chapter_step.StepError as error:
                raise Refusal(422, "chapters", str(error)) from None
            except StorageError:
                raise Refusal(500, "storage", messages.BAD_ACTION) from None

    def snippet(self, who: Principal, lesson_id: str) -> dict[str, str]:
        with self._connect() as db:
            try:
                made = snippet.snippet_for(
                    db,
                    lesson_id,
                    iss=who.iss,
                    context_id=who.context_id,
                    base_url=self._base,
                )
            except snippet.SnippetRefused as error:
                missing = str(error) == snippet_messages.NOT_FOUND
                raise Refusal(
                    404 if missing else 409,
                    "lesson_not_found" if missing else "snippet_refused",
                    str(error),
                ) from None
        return {"path": made.path, "html": made.html}

    def _who(self, who: Principal) -> approval.Who:
        return approval.Who(who.sub, who.iss, who.context_id)

    def approve(self, who: Principal, lesson_id: str) -> None:
        with self._connect() as db:
            try:
                approval.approve(db, self._store, lesson_id, self._who(who))
            except approval.Refused as error:
                raise Refusal(*_status(error)) from None
            except StorageError:
                raise Refusal(500, "storage", messages.BAD_ACTION) from None

    def discard_pending(self, who: Principal, lesson_id: str) -> None:
        with self._connect() as db:
            try:
                approval.discard_pending(db, self._store, lesson_id, self._who(who))
            except approval.Refused as error:
                raise Refusal(*_status(error)) from None
            except StorageError:
                raise Refusal(500, "storage", messages.BAD_ACTION) from None

    def reprocess(self, who: Principal, lesson_id: str) -> None:
        with self._connect() as db:
            course, lesson = self._lesson(db, who, lesson_id)
            try:
                PostgresRepository(db).request(
                    course, lesson, PIPELINE_VERSION, dry_run=False
                )
            except ReprocessRefused as error:
                raise Refusal(409, "reprocess_refused", str(error)) from None


def _status(error: approval.Refused) -> tuple[int, str, str]:
    text = str(error)
    if text == approval_messages.NOT_FOUND:
        return 404, "lesson_not_found", text
    return 409, "not_possible", text


__all__ = ["PostgresReview", "reprocess_messages"]

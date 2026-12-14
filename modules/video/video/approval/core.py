"""Approve and discard (design section 9, Q17).

A re-processed version of an approved lesson waits under `.pending/<folder>/` while the approved files
keep being served. Approving moves it into place (the old files go to `.trash/replaced/<folder>/`);
discarding deletes it. The lesson row is locked, so of an approve and a discard exactly one wins.
The files move one at a time: a reader in that moment can see a mix.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from audit_log import AuditEntry, record
from media_paths import require_slug, validate_relative_path

from media_storage.base import MediaStore, StorageError
from video.approval import messages
from video.logs import LOGGER_NAME

PENDING = ".pending/"
REPLACED = ".trash/replaced/"
SUPERSEDED = (
    ".trash/superseded/"  # the backup before the current one, while a swap runs
)

_LOCK = (
    "SELECT course_slug, lesson_id, state, review_state, pending_pipeline_version FROM video.lesson "
    "WHERE id = %s AND iss = %s AND lti_context_id = %s AND removed_at IS NULL FOR UPDATE"
)
# Asked after the lock, as its own statement, so it sees a job queued while we waited for the row.
_BUSY = "SELECT EXISTS (SELECT 1 FROM video.job WHERE lesson_id = %s AND state IN ('queued', 'running'))"


class Refused(Exception):
    """The text says why and what to do."""


@dataclass(frozen=True)
class Who:
    """From a checked mentor or administrator session, never from the request."""

    sub: str
    iss: str
    context_id: str


@dataclass(frozen=True)
class _Row:
    folder: str
    state: str
    review_state: str
    pending: str | None
    busy: bool


def _lock(db: Any, lesson: str, who: Who) -> _Row:
    row = db.execute(_LOCK, (lesson, who.iss, who.context_id)).fetchone()
    if row is None:
        raise Refused(messages.NOT_FOUND)
    course, lesson_id, state, review_state, pending = row
    busy = db.execute(_BUSY, (lesson,)).fetchone()[0]
    require_slug(course, "course_slug")
    if not validate_relative_path(lesson_id):
        raise Refused(messages.NOT_FOUND)
    return _Row(f"courses/{course}/{lesson_id}", state, review_state, pending, busy)


def _audit(db: Any, action: str, lesson: str, who: Who) -> None:
    record(
        db,
        AuditEntry(
            module="video",
            actor=who.sub,
            action=action,
            iss=who.iss,
            lti_context_id=who.context_id,
            object_ids={"lesson": lesson},
        ),
    )


class _Moves:
    """Moves that can all be taken back."""

    def __init__(self, store: MediaStore) -> None:
        self._store = store
        self._done: list[tuple[str, str]] = []

    def move(self, source: str, destination: str) -> None:
        self._store.move(source, destination)
        self._done.append((source, destination))

    def undo(self) -> None:
        for source, destination in reversed(self._done):
            self._store.move(destination, source)


def _swap(store: MediaStore, moves: _Moves, folder: str) -> list[str]:
    """Return the older backup's new keys: delete them only once the approval is committed."""
    waiting = store.list_keys(PENDING + folder)
    if (
        f"{PENDING}{folder}/lesson.json" not in waiting
    ):  # written last (FR-V-08): the set is whole
        raise Refused(messages.FILES_MISSING)
    aside = f"{SUPERSEDED}{uuid.uuid4().hex}/"  # a name no other run uses
    superseded = []
    for key in store.list_keys(REPLACED + folder):
        superseded.append(aside + key.removeprefix(REPLACED))
        moves.move(key, superseded[-1])
    for key in store.list_keys(folder):
        moves.move(key, REPLACED + key)
    for key in waiting:
        moves.move(key, key.removeprefix(PENDING))
    return superseded


def approve(db: Any, store: MediaStore, lesson: str, who: Who) -> None:
    """Approve the first run, or swap in and approve the waiting version."""
    moves = _Moves(store)
    superseded: list[str] = []
    try:
        with db.transaction():
            row = _lock(db, lesson, who)
            if row.state != "ready" or row.busy:  # its files may still be changing
                raise Refused(messages.NOT_READY)
            if row.pending is None and row.review_state == "approved":
                raise Refused(messages.ALREADY)
            if row.pending is not None:
                superseded = _swap(store, moves, row.folder)
            db.execute(
                "UPDATE video.lesson SET review_state = 'approved', approved_by_sub = %s, "
                "approved_at = now(), pipeline_version = coalesce(pending_pipeline_version, "
                "pipeline_version), pending_pipeline_version = NULL WHERE id = %s",
                (who.sub, lesson),
            )
            _audit(db, "lesson.approve", lesson, who)
    except BaseException:  # the database rolled back, so the files must too
        moves.undo()
        raise
    try:
        for key in superseded:
            store.delete(key)
    except StorageError:  # approved already; a left-over in the trash is never served
        logging.getLogger(LOGGER_NAME).warning("approval.old_backup_left_in_trash")


def discard_pending(db: Any, store: MediaStore, lesson: str, who: Who) -> None:
    """Forget the waiting version; the approved files stay served."""
    with db.transaction():
        row = _lock(db, lesson, who)
        if row.busy:  # a run is writing the waiting version now
            raise Refused(messages.NOT_READY)
        if row.pending is None:
            raise Refused(messages.NOTHING_WAITING)
        db.execute(
            "UPDATE video.lesson SET pending_pipeline_version = NULL WHERE id = %s",
            (lesson,),
        )
        _audit(db, "lesson.discard_pending", lesson, who)
        # Before the commit: the locked row lets no new run be queued until the files are gone.
        # lesson.json goes first, so a half-deleted version can never be approved.
        keys = store.list_keys(PENDING + row.folder)
        for key in sorted(keys, key=lambda k: not k.endswith("/lesson.json")):
            store.delete(key)

"""The changes themselves. Each one is a database change, its audit entry and the files, together:
if the entry or a file cannot be written, the transaction rolls back and moved files are moved back."""

from __future__ import annotations

from typing import Final

from media_storage.base import MediaStore
from video.retention import messages
from video.retention.repository import Lesson, RawFiles, Repository, Upload

REMOVED: Final = ".trash/removed/"
PENDING: Final = ".pending/"  # a re-processed version waiting for approval


class Failed(Exception):
    """A change could not be completed; the message says what to do."""


def in_published_area(key: str) -> bool:
    """Raw files are never under `courses/`, where the published lesson folders are."""
    return key.split("/")[0] == "courses"


def delete_raw(store: MediaStore, repo: Repository, raw: RawFiles) -> bool:
    lesson = raw.lesson
    with repo.transaction():
        if not repo.mark_raw_deleted(lesson.id):
            return False
        repo.record(
            "raw.delete", lesson.iss, lesson.context_id,
            {"lesson": lesson.id, "files": len(raw.keys)},
        )  # fmt: skip
        # Last, so a failure rolls the mark back and the next run tries again.
        for key in raw.keys:
            store.delete(key)
    return True


def remove_upload(store: MediaStore, repo: Repository, upload: Upload) -> bool:
    with repo.transaction():
        if not repo.delete_upload(upload.id):
            return False
        repo.record(
            "upload.abandoned.delete", upload.iss, upload.context_id,
            {"lesson": upload.lesson_id, "upload": upload.id},
        )  # fmt: skip
        store.delete(upload.key)
    return True


def _move_all(
    store: MediaStore, moves: list[tuple[str, str]], done: list[tuple[str, str]]
) -> None:
    for source, target in moves:
        store.move(source, target)
        done.append((source, target))


def _move_back(
    store: MediaStore, done: list[tuple[str, str]], source: str, target: str
) -> None:
    try:
        for before, after in reversed(done):
            store.move(after, before)
    except Exception:
        raise Failed(messages.BY_HAND.format(source=target, target=source)) from None


def lesson_keys(store: MediaStore, folder: str) -> list[str]:
    """The published folder and any version waiting for approval: they are removed together."""
    return store.list_keys(folder) + store.list_keys(PENDING + folder)


def trashed_keys(store: MediaStore, folder: str) -> list[str]:
    return store.list_keys(REMOVED + folder) + store.list_keys(
        REMOVED + PENDING + folder
    )


def purge_lesson(store: MediaStore, repo: Repository, lesson: Lesson) -> bool:
    """Delete for good what was removed more than TRASH_DAYS ago."""
    keys = trashed_keys(store, lesson.folder)
    with repo.transaction():
        if not repo.claim_expired(lesson.id):
            return False
        repo.record(
            "lesson.purge", lesson.iss, lesson.context_id,
            {"lesson": lesson.id, "files": len(keys)},
        )  # fmt: skip
        # Last, so a failure is tried again by the next run.
        for key in keys:
            store.delete(key)
    return True


def remove_lesson(store: MediaStore, repo: Repository, lesson: Lesson) -> bool:
    folder = lesson.folder
    done: list[tuple[str, str]] = []
    try:
        with repo.transaction():
            if not repo.mark_removed(lesson.id):
                return False
            repo.record(
                "lesson.remove", lesson.iss, lesson.context_id, {"lesson": lesson.id}
            )
            _move_all(
                store, [(k, REMOVED + k) for k in lesson_keys(store, folder)], done
            )
    except BaseException:  # also a failed commit or Ctrl+C
        _move_back(store, done, folder, REMOVED + folder)
        raise
    return True


def restore_lesson(
    store: MediaStore, repo: Repository, lesson: Lesson, keys: list[str]
) -> bool:
    folder = lesson.folder
    done: list[tuple[str, str]] = []
    try:
        with repo.transaction():
            if not repo.mark_restored(lesson.id):
                return False
            repo.record(
                "lesson.restore", lesson.iss, lesson.context_id, {"lesson": lesson.id}
            )
            _move_all(store, [(k, k.removeprefix(REMOVED)) for k in keys], done)
    except BaseException:
        _move_back(store, done, REMOVED + folder, folder)
        raise
    return True

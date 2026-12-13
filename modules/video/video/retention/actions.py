"""The changes themselves. Each one is a database change, its audit entry and the files, together:
if the entry or a file cannot be written, the transaction rolls back and moved files are moved back."""

from __future__ import annotations

from typing import Final

from media_storage.base import MediaStore
from video.retention import messages
from video.retention.repository import Lesson, RawFiles, Repository, Upload

REMOVED: Final = ".trash/removed/"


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
            _move_all(store, [(k, REMOVED + k) for k in store.list_keys(folder)], done)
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

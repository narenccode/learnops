"""A mentor edits chapter titles (FR-V-05, design Q4: titles only, never times).

The audit entry, the old file's backup and the new file go together: an entry that cannot be recorded
means no change, and a failed commit puts the old file back. Each entry carries how many titles
changed, for the "manual chapter edits per lesson" measure.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from typing import Any, Final, Protocol

from audit_log import AuditEntry, Connection, record

from media_storage.base import MediaStore, NotFoundError, StorageError
from video.chapters import messages, step

MAX_TITLE: Final = 200
MAX_BYTES: Final = 1_000_000
_JOINERS: Final = "\u200c\u200d"  # needed to write Indic scripts
# A session lock, not a row lock: the old file is put back after a failed commit, when the
# transaction's own locks are already gone.
_LOCK: Final = "SELECT pg_advisory_lock(hashtextextended(%s, 0))"
_UNLOCK: Final = "SELECT pg_advisory_unlock(hashtextextended(%s, 0))"


class Database(Connection, Protocol):
    def transaction(self) -> AbstractContextManager[Any]: ...


@contextmanager
def _one_editor(database: Database, lesson: str) -> Iterator[None]:
    """One title edit of a lesson at a time, so that one edit's undo cannot overwrite another's
    committed file. `database` must be in autocommit mode."""
    name = f"video.chapters:{lesson}"
    database.execute(_LOCK, (name,))
    try:
        yield
    finally:
        with suppress(Exception):  # a lost connection releases the lock by itself
            database.execute(_UNLOCK, (name,))


def _read(store: MediaStore, lesson: str) -> list[dict[str, Any]]:
    key = f"{lesson}/{step.CHAPTERS_FILE}"
    try:
        if not store.exists(key):
            raise step.StepError(messages.EDIT_NO_CHAPTERS)
        chapters = json.loads(store.read_bytes(key, max_bytes=MAX_BYTES))
    except NotFoundError:  # removed between the two calls
        raise step.StepError(messages.EDIT_NO_CHAPTERS) from None
    except StorageError:  # its text is not for the user
        raise step.StepError(messages.EDIT_STORE_FAILED) from None
    except (ValueError, RecursionError):
        raise step.StepError(messages.EDIT_BAD_FILE) from None
    if step.chapter_issues(chapters, None):
        raise step.StepError(messages.EDIT_BAD_FILE)
    return list(chapters)


def _clean(title: object) -> str:
    text = " ".join(title.split()) if isinstance(title, str) else ""
    # isprintable() also refuses invisible and direction-changing characters. The two joiners are
    # allowed inside a title, but a title of nothing else would look empty.
    visible = "".join(c for c in text if c not in _JOINERS)
    if not visible.strip() or len(text) > MAX_TITLE or not visible.isprintable():
        raise step.StepError(messages.EDIT_BAD_TITLE)
    return text


def edit_titles(
    store: MediaStore,
    database: Database,
    lesson: str,
    titles: list[str],
    *,
    iss: str,
    context_id: str,
    user: str,
    lesson_record: str,
    stamp: str,
) -> int:
    """Replace the titles, one per chapter in order. Returns how many changed (0 writes nothing).

    `iss`, `context_id` and `user` must come from a checked LTI session, and `lesson` (the folder) and
    `lesson_record` (its id) from that course's row in `video.lesson`, never from the request.
    """
    with _one_editor(database, lesson):
        return _edit(
            store, database, lesson, titles,
            iss=iss, context_id=context_id, user=user,
            lesson_record=lesson_record, stamp=stamp,
        )  # fmt: skip


def _edit(
    store: MediaStore,
    database: Database,
    lesson: str,
    titles: list[str],
    *,
    iss: str,
    context_id: str,
    user: str,
    lesson_record: str,
    stamp: str,
) -> int:
    chapters = _read(store, lesson)
    if len(titles) != len(chapters):
        raise step.StepError(messages.EDIT_WRONG_COUNT.format(count=len(chapters)))
    new = [
        {**chapter, "title": _clean(title)}
        for chapter, title in zip(chapters, titles, strict=True)
    ]
    changed = sum(a["title"] != b["title"] for a, b in zip(chapters, new, strict=True))
    if not changed:
        return 0
    entry = AuditEntry(
        module="video",
        actor=user,
        action="chapters.edit",
        iss=iss,
        lti_context_id=context_id,
        object_ids={"lesson": lesson_record, "changed": changed},
    )
    written, kept = False, None
    try:
        with database.transaction():
            record(database, entry)
            # A random part: two edits in the same second would both find the same name free, and
            # one backup would overwrite the other.
            kept = step.write_chapters(
                store, lesson, new, f"{stamp}-{uuid.uuid4().hex}"
            )
            written = True
    except BaseException as error:  # Ctrl+C too: no changed file without its entry
        if written and kept is not None:  # the commit itself failed
            _put_back(store, lesson, kept)
            if isinstance(error, Exception):
                raise step.StepError(messages.EDIT_NOT_RECORDED) from None
        if isinstance(
            error, StorageError
        ):  # put_bytes is all or nothing: the file is as it was
            raise step.StepError(messages.EDIT_STORE_FAILED) from None
        raise
    return changed


def _put_back(store: MediaStore, lesson: str, kept: str) -> None:
    target = f"{lesson}/{step.CHAPTERS_FILE}"
    try:
        store.put_bytes(target, store.read_bytes(kept))
    except Exception:
        raise step.StepError(
            messages.EDIT_RESTORE_BY_HAND.format(backup=kept, target=target)
        ) from None

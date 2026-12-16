"""Take an uploaded backup and queue its check (FR-C-09; checker design §6.1, PRD SEC-05).

The web service calls `queue_backup`. The file is stored under a random name in
`CHECKER_UPLOAD_DIR`, outside any web root; the name the mentor gave it is only data in the run.
Nothing here reads the backup: that is the check worker's job, which also deletes the file.
"""

from __future__ import annotations

import datetime
import os
import re
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

import psycopg

from . import messages, runs

DEFAULT_MAX_UPLOAD_MB = 50  # checker design §7, CHECKER_MAX_UPLOAD_MB
GZIP_MAGIC = b"\x1f\x8b"  # a Moodle backup is a gzip tar
_CHUNK = 1024 * 1024
LEFTOVER_AFTER_SECONDS = 3600  # far longer than one upload request takes
_OWN_NAME = re.compile(r"[0-9a-f]{32}\.mbz")  # what queue_backup names a file


class UploadRefused(Exception):
    """The upload is not queued. `code` is stable and `message` says what to do (PRD UI-05)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def queue_backup(
    connection: psycopg.Connection[Any],
    stream: BinaryIO,
    filename: str,
    *,
    owner: runs.Owner,
    run_date: datetime.date,
    upload_dir: Path,
    max_bytes: int,
    on_queued: Callable[[UUID], None] | None = None,
) -> UUID:
    """Store the upload and queue one run for it. Nothing stays behind when either step fails."""
    upload = f"{secrets.token_hex(16)}.mbz"
    if not filename.lower().endswith(".mbz"):
        raise UploadRefused("upload_not_mbz", messages.UPLOAD_NOT_MBZ)
    try:
        source = runs.Source("mbz", filename, upload)
    except ValueError:  # a path, control characters or a name that is too long
        raise UploadRefused("upload_bad_name", messages.UPLOAD_BAD_NAME) from None
    path = upload_dir / upload
    try:
        _store(stream, path, max_bytes)
        run_id = runs.create(connection, source, run_date, owner)
        if on_queued is not None:  # the audit entry: a failure here keeps no upload
            on_queued(run_id)
        return run_id
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def remove_leftovers(
    connection: psycopg.Connection[Any],
    upload_dir: Path,
    *,
    older_than_seconds: int = LEFTOVER_AFTER_SECONDS,
) -> int:
    """Delete old uploads that no queued or running run names. Returns how many.

    A commit can fail after the file was stored. Whether it failed or only the answer was lost is
    not known then, so the file is not deleted at once: the table decides, later."""
    before = time.time() - older_than_seconds
    old = [
        path
        for path in upload_dir.iterdir()
        if _OWN_NAME.fullmatch(path.name)
        and not path.is_symlink()
        and path.stat().st_mtime < before
    ]
    if not old:
        return 0
    needed = runs.waiting_uploads(connection)
    leftovers = [path for path in old if path.name not in needed]
    for path in leftovers:
        path.unlink(missing_ok=True)
    return len(leftovers)


def _store(stream: BinaryIO, path: Path, max_bytes: int) -> None:
    """Copy the stream to a new file that only this service's user can read."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    size = 0
    head = b""
    with os.fdopen(descriptor, "wb") as target:
        while chunk := stream.read(_CHUNK):
            size += len(chunk)
            if size > max_bytes:
                raise UploadRefused(
                    "upload_too_large",
                    messages.UPLOAD_TOO_LARGE.format(limit=max_bytes // _CHUNK),
                )
            if len(head) < len(GZIP_MAGIC):
                head += chunk[: len(GZIP_MAGIC) - len(head)]
            target.write(chunk)
    if not size:
        raise UploadRefused("upload_empty", messages.UPLOAD_EMPTY)
    if head != GZIP_MAGIC:
        raise UploadRefused("upload_not_mbz", messages.UPLOAD_NOT_MBZ)

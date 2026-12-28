"""`python -m video.restore_check [--check]`: is every media file the database expects there? (OPS-08)

For an administrator, after a restore. It only reads, so --check and --dry-run do the same as a plain
run and there is nothing to undo. Exit codes (OPS-05): 0 nothing missing, 1 something is, 2 error.
It checks that files are there and listed, not that their bytes are the same as before the backup.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import NoReturn, Protocol

from media_storage.base import MediaStore
from media_storage.config import StorageSettings, create_store
from video.manifest import step as manifest
from video.restore_check import messages
from video.slides import step as slides

RAW_UPLOADS = (
    "SELECT u.storage_key FROM video.upload u JOIN video.lesson l ON l.id = u.lesson_id "
    "WHERE u.state = 'complete' AND l.raw_deleted_at IS NULL AND l.removed_at IS NULL "
    "ORDER BY u.storage_key"
)
READY_LESSONS = (
    "SELECT course_slug, lesson_id FROM video.lesson "
    "WHERE state = 'ready' AND removed_at IS NULL ORDER BY course_slug, lesson_id"
)


class Repository(Protocol):
    def raw_keys(self) -> list[str]: ...
    def ready_folders(self) -> list[str]: ...


class _Postgres:
    def __init__(self, url: str) -> None:
        import psycopg  # only a real run needs the driver

        self._db = psycopg.connect(
            url,
            autocommit=True,
            connect_timeout=10,
            options="-c default_transaction_read_only=on",  # "it only reads" holds if the code changes
        )

    def raw_keys(self) -> list[str]:
        return [str(row[0]) for row in self._db.execute(RAW_UPLOADS).fetchall()]

    def ready_folders(self) -> list[str]:
        rows = self._db.execute(READY_LESSONS).fetchall()
        return [f"courses/{course}/{lesson}" for course, lesson in rows]


class _Error(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Error(messages.BAD_OPTIONS)


def problems(store: MediaStore, raw_keys: list[str], folders: list[str]) -> list[str]:
    found = [
        messages.RAW_MISSING.format(key=k) for k in raw_keys if not store.exists(k)
    ]
    for folder in folders:
        listed = manifest.check(store, folder)  # lesson.json, its files and poster.jpg
        if store.exists(f"{folder}/{slides.INDEX_FILE}"):
            listed += slides.check(store, folder)  # the thumbnails slides.json names
        found += [messages.PROBLEM.format(folder=folder, problem=p) for p in listed]
    return found


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    connect: Callable[[str], Repository] = _Postgres,
) -> int:
    env = os.environ if env is None else env
    try:
        parser = _Parser(prog="python -m video.restore_check", description=__doc__)
        parser.add_argument("--check", action="store_true", help="read only (always)")
        parser.add_argument("--dry-run", action="store_true", help="read only (always)")
        parser.parse_args(argv)
        url = env.get("VIDEO_DATABASE_URL", "").strip()
        if not url:
            raise _Error(messages.NO_DATABASE)
        repository = connect(url)
        store = create_store(StorageSettings.from_env(env))
        raw, folders = repository.raw_keys(), repository.ready_folders()
        found = problems(store, raw, folders)
    except _Error as error:
        print(error, file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - a driver's text can hold the address
        print(messages.FAILED.format(kind=type(error).__name__), file=sys.stderr)
        return 2
    if found:
        print("\n".join(found))
        print(messages.FOUND.format(count=len(found)), file=sys.stderr)
        return 1
    print(messages.OK.format(raw=len(raw), lessons=len(folders)))
    return 0

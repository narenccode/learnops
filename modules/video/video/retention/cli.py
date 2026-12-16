"""`python -m video.retention [--check | --apply [--lessons] | --restore FOLDER] [--dry-run]` (FR-V-15).

Without --apply or --restore nothing changes. Exit codes (design section 6, OPS-05): 0 done or nothing
due, 1 something is due (--check), 2 error. --config is a YAML file of non-secret options; the command
line wins over it (decision 0020).
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import yaml
from audit_log.entry import AuditError

from media_storage.base import InvalidKeyError, MediaStore, StorageError, check_prefix
from media_storage.config import StorageConfigError, StorageSettings, create_store
from video.retention import actions, messages
from video.retention.repository import (
    ACTOR,
    Lesson,
    PostgresRepository,
    RawFiles,
    Repository,
    Upload,
)

CONFIG_KEYS = ("dry-run", "check", "lessons")
DEFAULT_RAW_DAYS = 30


class _Refused(Exception):
    pass


class _Loader(yaml.SafeLoader):
    """SafeLoader that refuses a repeated key: keeping the last value could switch a dry run off."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        seen: set[str] = set()
        for key_node, _ in node.value:
            if isinstance(key_node, yaml.ScalarNode):
                if key_node.value in seen:
                    raise _Refused(messages.CONFIG_FAILED)
                seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Refused(messages.BAD_OPTIONS)


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.retention", description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="exit 1 when something is due"
    )
    mode.add_argument(
        "--apply", action="store_true", help="delete and remove what is due"
    )
    mode.add_argument("--restore", metavar="FOLDER", help="bring a removed lesson back")
    parser.add_argument("--lessons", action="store_true", help="include old lessons")
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--config", type=Path, help="YAML file of options")
    return parser


def _read_config(path: Path, keys: tuple[str, ...] = CONFIG_KEYS) -> dict[str, Any]:
    try:
        loaded = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)  # noqa: S506
    except _Refused:
        raise
    except Exception:
        raise _Refused(messages.CONFIG_FAILED) from None
    if not isinstance(loaded, dict) or not all(
        k in keys and isinstance(v, bool) for k, v in loaded.items()
    ):
        raise _Refused(messages.CONFIG_FAILED)
    return loaded


def _days(env: Mapping[str, str], name: str, default: int | None) -> int | None:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    if not (raw.isascii() and raw.isdigit() and len(raw) < 7 and int(raw) > 0):
        raise _Refused(messages.BAD_SETTING.format(name=name))
    return int(raw)


def _connect(url: str, actor: str = ACTOR) -> Repository:
    import psycopg  # only a real run needs the driver

    connection = psycopg.connect(url, autocommit=True, connect_timeout=10)
    return PostgresRepository(connection, actor)


@dataclass
class _Due:
    raw: list[RawFiles]
    stale: list[Upload]
    lessons: list[Lesson]
    expired: list[Lesson]


def _show(due: _Due) -> None:
    for raw in due.raw:
        print(messages.RAW_DUE.format(folder=raw.lesson.folder, count=len(raw.keys)))
    for upload in due.stale:
        print(messages.STALE_DUE.format(upload=upload.id, lesson=upload.lesson_id))
    for lesson in due.lessons:
        print(messages.LESSON_DUE.format(folder=lesson.folder))
    for lesson in due.expired:
        print(messages.PURGE_DUE.format(folder=lesson.folder))


def _apply(store: MediaStore, repo: Repository, due: _Due) -> int:
    raw = stale = lessons = code = 0
    for item in due.raw:
        if any(actions.in_published_area(key) for key in item.keys):
            print(
                messages.PUBLISHED_AREA.format(name=item.lesson.folder), file=sys.stderr
            )
            code = 2
        else:
            raw += actions.delete_raw(store, repo, item)
    for upload in due.stale:
        if actions.in_published_area(upload.key):
            print(messages.PUBLISHED_AREA.format(name=upload.id), file=sys.stderr)
            code = 2
        else:
            stale += actions.remove_upload(store, repo, upload)
    for lesson in due.lessons:
        lessons += actions.remove_lesson(store, repo, lesson)
    purged = sum(actions.purge_lesson(store, repo, lesson) for lesson in due.expired)
    print(messages.DONE.format(raw=raw, stale=stale, lessons=lessons, purged=purged))
    print(messages.UNDO)
    return code


def _folder(name: str) -> tuple[str, str, str]:
    """(folder, course slug, lesson id) of `courses/<course>/<module>/<lesson>`."""
    try:
        folder = check_prefix(name)
    except InvalidKeyError:
        raise _Refused(messages.NOT_A_LESSON) from None
    parts = folder.split("/")
    if len(parts) != 4 or parts[0] != "courses":
        raise _Refused(messages.NOT_A_LESSON)
    return folder, parts[1], f"{parts[2]}/{parts[3]}"


def _restore(store: MediaStore, repo: Repository, name: str, dry_run: bool) -> int:
    folder, course, lesson_id = _folder(name)
    lesson = repo.removed_lesson(course, lesson_id)
    keys = actions.trashed_keys(store, folder)
    # A lesson removed before it made any file has nothing to move back; that is still a restore.
    if lesson is None or not lesson.restorable:
        raise _Refused(messages.NOT_REMOVED)
    if actions.lesson_keys(store, folder):
        raise _Refused(messages.IN_THE_WAY)
    if dry_run:
        print(messages.WOULD_RESTORE.format(folder=folder, count=len(keys)))
        return 0
    if not actions.restore_lesson(store, repo, lesson, keys):
        raise _Refused(messages.NOT_REMOVED)
    print(messages.RESTORED.format(folder=folder))
    return 0


def _run(
    options: argparse.Namespace,
    env: Mapping[str, str],
    store: MediaStore | None,
    connect: Callable[[str], Repository],
    ask: Callable[[str], str],
) -> int:
    config = _read_config(options.config) if options.config else {}
    dry_run = options.dry_run or config.get("dry-run", False)
    check = options.check or (config.get("check", False) and not options.apply)
    with_lessons = options.lessons or config.get("lessons", False)
    raw_days = _days(env, "RETENTION_RAW_DAYS", DEFAULT_RAW_DAYS)
    lesson_days = _days(env, "VIDEO_LESSON_MAX_AGE_DAYS", None)
    if with_lessons and lesson_days is None:
        raise _Refused(messages.LESSONS_OFF)
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if not url:
        raise _Refused(messages.NO_DATABASE)
    if store is None:
        store = create_store(StorageSettings.from_env(env))
    repo = connect(url)
    try:
        if options.restore:
            return _restore(store, repo, options.restore, dry_run)
        assert raw_days is not None  # it has a default
        # --check lists old lessons whenever an age is set; --apply removes them only with --lessons.
        wanted = lesson_days if (with_lessons or not options.apply) else None
        due = _Due(
            repo.due_raw(raw_days),
            repo.stale_uploads(),
            repo.old_lessons(wanted) if wanted else [],
            [
                x
                for x in repo.expired_lessons()
                if actions.purgeable_keys(store, x.folder)
            ],
        )
        if not (due.raw or due.stale or due.lessons or due.expired):
            print(messages.NOTHING_DUE)
            return 0
        _show(due)
        if check:
            return 1
        if dry_run or not options.apply:
            print(messages.NOT_CHANGED)
            return 0
        if (
            due.lessons
            and ask(messages.CONFIRM.format(count=len(due.lessons))).strip() != "yes"
        ):
            raise _Refused(messages.NOT_CONFIRMED)
        return _apply(store, repo, due)
    finally:
        repo.close()


def _ask(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        return ""


def guarded(run: Callable[[], int]) -> int:
    """Turn every failure into a message and exit code 2."""
    try:
        return run()
    except (_Refused, actions.Failed, StorageConfigError) as error:
        print(str(error), file=sys.stderr)
    except StorageError:
        print(messages.STORE_FAILED, file=sys.stderr)
    except AuditError:
        print(messages.AUDIT_FAILED, file=sys.stderr)
    except Exception as error:
        # Only the type: a driver's or store's text can hold addresses, passwords or paths.
        print(messages.UNEXPECTED.format(error=type(error).__name__), file=sys.stderr)
    return 2


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    store: MediaStore | None = None,
    connect: Callable[[str], Repository] = _connect,
    ask: Callable[[str], str] = _ask,
) -> int:
    def run() -> int:
        options = _parser().parse_args(argv)
        return _run(options, os.environ if env is None else env, store, connect, ask)

    return guarded(run)

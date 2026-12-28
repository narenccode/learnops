"""`python -m video.reprocess courses/<course>/<module>/<lesson> [--check | --dry-run]` (FR-V-11).

For an administrator. Exit codes (design section 6, OPS-05): 0 queued or possible, 1 refused, 2 error.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NoReturn, Protocol

import yaml

from media_paths import require_slug, validate_relative_path
from video.manifest.step import PIPELINE_VERSION
from video.reprocess import messages
from video.reprocess.repository import PostgresRepository, Refused


class Repository(Protocol):
    def request(
        self, course: str, lesson_id: str, version: str, *, dry_run: bool
    ) -> None: ...


class _Error(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Error(messages.BAD_OPTIONS)


def _dry_run_from(path: Path | None) -> bool:
    if path is None:
        return False
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        raise _Error(messages.CONFIG_FAILED) from None
    if not isinstance(loaded, dict) or not all(
        k in ("dry-run", "check") and isinstance(v, bool) for k, v in loaded.items()
    ):
        raise _Error(messages.CONFIG_FAILED)
    return any(loaded.values())


def _names(folder: str) -> tuple[str, str]:
    parts = folder.split("/")
    try:
        if (
            len(parts) != 4
            or parts[0] != "courses"
            or not validate_relative_path(folder)
        ):
            raise ValueError(folder)
        return require_slug(parts[1], "course_slug"), "/".join(parts[2:])
    except ValueError:
        raise _Error(messages.NOT_A_LESSON) from None


def _connect(url: str) -> Repository:
    import psycopg  # only a real run needs the driver

    return PostgresRepository(psycopg.connect(url, autocommit=True, connect_timeout=10))


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    connect: Callable[[str], Repository] = _connect,
) -> int:
    env = os.environ if env is None else env
    try:
        parser = _Parser(prog="python -m video.reprocess", description=__doc__)
        parser.add_argument("lesson", help="courses/<course>/<module>/<lesson>")
        parser.add_argument(
            "--check", action="store_true", help="only say if it is possible"
        )
        parser.add_argument("--dry-run", action="store_true", help="change nothing")
        parser.add_argument("--config", type=Path, help="YAML file of options")
        options = parser.parse_args(argv)
        dry_run = options.check or options.dry_run or _dry_run_from(options.config)
        course, lesson_id = _names(options.lesson)
        url = env.get("VIDEO_DATABASE_URL", "").strip()
        if not url:
            raise _Error(messages.NO_DATABASE)
        connect(url).request(course, lesson_id, PIPELINE_VERSION, dry_run=dry_run)
    except Refused as refused:
        print(refused, file=sys.stderr)
        return 1
    except _Error as error:
        print(error, file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - a driver's text can hold the address
        print(messages.FAILED.format(kind=type(error).__name__), file=sys.stderr)
        return 2
    message = messages.WOULD if dry_run else messages.QUEUED
    print(message.format(folder=options.lesson, version=PIPELINE_VERSION))
    if not dry_run:
        print(messages.UNDO)
    return 0

"""`python -m video.manifest <lesson> --title TEXT [--dry-run | --check] [--config FILE]` (FR-V-08).

Exit codes (design section 6, OPS-05): 0 done or OK, 1 problems found by --check, 2 error.
--config is a YAML file of non-secret options; the command line wins over it (decision 0020).
The ffprobe settings come from the environment. --check does not need a title.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

import yaml

from video.manifest import messages, step
from video.storage.base import (
    InvalidKeyError,
    MediaStore,
    StorageError,
    check_prefix,
    servable,
)
from video.storage.config import StorageConfigError, StorageSettings, create_store
from video.transcode.errors import TranscodeError
from video.transcode.runner import Runner, SubprocessRunner
from video.transcode.settings import FfmpegSettings

CONFIG_TYPES: dict[str, type] = {
    "lesson": str,
    "title": str,
    "dry-run": bool,
    "check": bool,
}


class _Refused(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Refused(messages.BAD_OPTIONS)


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.manifest", description=__doc__)
    parser.add_argument("lesson", nargs="?", help="lesson folder in the media store")
    parser.add_argument("--title", help="lesson title shown to learners")
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--check", action="store_true", help="check, read only")
    parser.add_argument("--config", type=Path, help="YAML file of these options")
    return parser


def _read_config(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        raise _Refused(messages.CONFIG_FAILED) from None
    if not isinstance(loaded, dict) or not all(
        key in CONFIG_TYPES and isinstance(value, CONFIG_TYPES[key])
        for key, value in loaded.items()
    ):
        raise _Refused(messages.CONFIG_FAILED)
    return loaded


def _lesson(value: object) -> str:
    if not value:
        raise _Refused(messages.NO_LESSON)
    try:
        lesson = check_prefix(value)
    except InvalidKeyError:
        raise _Refused(messages.LESSON_INVALID) from None
    if not lesson or not servable(f"{lesson}/{step.MANIFEST}"):
        raise _Refused(messages.LESSON_INVALID)
    return lesson


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check(store: MediaStore, lesson: str) -> int:
    problems = step.check(store, lesson)
    print("\n".join(problems) or messages.CHECK_OK.format(lesson=lesson))
    return 1 if problems else 0


def main(
    argv: Sequence[str],
    *,
    store: MediaStore | None = None,
    runner: Runner | None = None,
    env: Mapping[str, str] | None = None,
    now: Callable[[], str] = _now,
) -> int:
    env = os.environ if env is None else env
    try:
        args = _parser().parse_args(list(argv))
        config = _read_config(args.config) if args.config else {}
        dry_run = args.dry_run or config.get("dry-run", False)
        check = args.check or config.get("check", False)
        if dry_run and check:
            raise _Refused(messages.BOTH_MODES)
        lesson = _lesson(args.lesson or config.get("lesson"))
        title = (args.title or config.get("title") or "").strip()
        if not check and not title:
            raise _Refused(messages.NO_TITLE)
        if store is None:
            store = create_store(StorageSettings.from_env(env))
        if check:
            return _check(store, lesson)
        step.refuse_published(store, lesson)
        settings = FfmpegSettings.from_env(env)
        plan = step.build(
            store, lesson, title,
            runner=runner or SubprocessRunner(settings.timeout_seconds),
            ffprobe=settings.ffprobe, completed_at=now(),
        )  # fmt: skip
        if dry_run:
            cues = messages.DRY_RUN_CUES if plan.write_cues else ""
            print(messages.DRY_RUN.format(lesson=lesson, cues=cues))
            return 0
        step.write(store, lesson, plan)
    except (_Refused, step.StepError, StorageConfigError, TranscodeError) as error:
        print(str(error), file=sys.stderr)
        return 2
    except StorageError as error:
        print(messages.STORE_FAILED.format(detail=error), file=sys.stderr)
        return 2
    files = "lesson.json and cues.json" if plan.write_cues else "lesson.json"
    print(messages.WRITTEN.format(lesson=lesson))
    print(messages.UNDO.format(files=files, lesson=lesson))
    return 0

"""`python -m video.slides <lesson> [--threshold N] [--dry-run | --check] [--config FILE]` (FR-V-07).

Exit codes (design section 6, OPS-05): 0 done or OK, 1 problems found by --check, 2 error.
--config is a YAML file of non-secret options; the command line wins over it (decision 0020).
FEATURE_SLIDE_INDEX (default true) and the ffmpeg settings come from the environment.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from collections.abc import Callable, Hashable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

import yaml

from video.slides import messages, step
from video.step_audit import NotRecorded, record_start
from media_storage.base import (
    InvalidKeyError,
    MediaStore,
    StorageError,
    check_prefix,
    servable,
)
from media_storage.config import StorageConfigError, StorageSettings, create_store
from video.transcode.errors import TranscodeError
from video.transcode.runner import Runner, SubprocessRunner
from video.transcode.settings import FfmpegSettings

CONFIG_TYPES: dict[str, tuple[type, ...]] = {
    "lesson": (str,),
    "threshold": (int, float),
    "dry-run": (bool,),
    "check": (bool,),
}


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
    parser = _Parser(prog="python -m video.slides", description=__doc__)
    parser.add_argument("lesson", nargs="?", help="lesson folder in the media store")
    parser.add_argument("--threshold", help="scene change threshold, between 0 and 1")
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--check", action="store_true", help="check, read only")
    parser.add_argument("--config", type=Path, help="YAML file of these options")
    return parser


def _fits(key: str, value: object) -> bool:
    types = CONFIG_TYPES.get(key)
    # bool is an int in Python, so a number option must refuse it explicitly.
    return (
        bool(types)
        and isinstance(value, types or ())
        and (types == (bool,) or not isinstance(value, bool))
    )


def _read_config(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
        loaded = yaml.load(text, Loader=_Loader)  # noqa: S506 - a SafeLoader subclass
    except _Refused:
        raise
    except Exception:
        # Not only YAMLError: bad tags raise other types, whose text can quote the file.
        raise _Refused(messages.CONFIG_FAILED) from None
    if not isinstance(loaded, dict) or not all(_fits(k, v) for k, v in loaded.items()):
        raise _Refused(messages.CONFIG_FAILED)
    return loaded


def _lesson(value: object) -> str:
    if not value:
        raise _Refused(messages.NO_LESSON)
    try:
        lesson = check_prefix(value)
    except InvalidKeyError:
        raise _Refused(messages.LESSON_INVALID) from None
    if not lesson or not servable(f"{lesson}/{step.INDEX_FILE}"):
        raise _Refused(messages.LESSON_INVALID)
    return lesson


def _threshold(value: object) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise _Refused(messages.BAD_THRESHOLD) from None
    if not math.isfinite(number) or not 0 < number < 1:
        raise _Refused(messages.BAD_THRESHOLD)
    return number


def _dry_run(store: MediaStore, lesson: str, threshold: float, stamp: str) -> int:
    step.refuse_unready(store, lesson)
    replace = ""
    if store.exists(f"{lesson}/{step.INDEX_FILE}"):
        trash = step.trash_folder(store, lesson, stamp)
        replace = messages.DRY_RUN_REPLACE.format(trash=trash)
    print(messages.DRY_RUN.format(threshold=threshold, lesson=lesson, replace=replace))
    return 0


def _check(store: MediaStore, lesson: str) -> int:
    problems = step.check(store, lesson)
    print("\n".join(problems) or messages.CHECK_OK.format(lesson=lesson))
    return 1 if problems else 0


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def main(
    argv: Sequence[str],
    *,
    store: MediaStore | None = None,
    runner: Runner | None = None,
    env: Mapping[str, str] | None = None,
    now: Callable[[], str] = _stamp,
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
        given = (
            args.threshold if args.threshold is not None else config.get("threshold")
        )
        threshold = _threshold(step.SCENE_THRESHOLD if given is None else given)
        if not check and not step.enabled(env):
            print(messages.SWITCHED_OFF)
            return 0
        if store is None:
            store = create_store(StorageSettings.from_env(env))
        if check:
            return _check(store, lesson)
        if dry_run:
            return _dry_run(store, lesson, threshold, now())
        settings = FfmpegSettings.from_env(env)
        record_start(env, "slides", lesson.split("/"))
        count, kept = step.run(
            store, lesson,
            runner=runner or SubprocessRunner(settings.timeout_seconds),
            ffmpeg=settings.ffmpeg, threshold=threshold, stamp=now(),
        )  # fmt: skip
    except (
        _Refused,
        step.StepError,
        StorageConfigError,
        TranscodeError,
        NotRecorded,
    ) as error:
        print(str(error), file=sys.stderr)
        return 2
    except StorageError:
        # The error's text can name paths or the backend, so none of it is shown.
        print(messages.STORE_FAILED, file=sys.stderr)
        return 2
    except Exception as error:
        # A crash would exit 1, which means "--check found problems" (OPS-05). Only the type
        # is shown: the text of an unforeseen error can hold paths or file content.
        print(messages.UNEXPECTED.format(error=type(error).__name__), file=sys.stderr)
        return 2
    print(messages.WRITTEN.format(count=count, lesson=lesson))
    if kept is None:
        print(messages.UNDO_FIRST.format(lesson=lesson))
    else:
        print(messages.UNDO_REPLACED.format(trash=kept, lesson=lesson))
    return 0

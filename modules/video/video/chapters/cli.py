"""`python -m video.chapters <lesson> [--duration-s N] [--dry-run | --check] [--config FILE]`.

Exit codes (design section 6, OPS-05): 0 done or OK, 1 problems found by --check, 2 error.
--config is a YAML file of non-secret options; the command line wins over it (decision 0020).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections.abc import Callable, Hashable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

import yaml
from model_interface import ModelError
from model_interface.config import ConfigError as ModelConfigError

from video.chapters import messages, step
from video.model_calls import CallLogError, model_calls_logged
from video.transcode.errors import TranscodeError
from video.transcode.probe import probe
from video.transcode.runner import Runner, SubprocessRunner
from video.transcode.settings import FfmpegSettings
from media_storage.base import (
    InvalidKeyError,
    MediaStore,
    StorageError,
    check_prefix,
    servable,
)
from media_storage.config import StorageConfigError, StorageSettings, create_store

CONFIG_TYPES: dict[str, tuple[tuple[type, ...], str]] = {
    "lesson": ((str,), "text"),
    "duration-s": ((int, float), "a number of seconds"),
    "dry-run": ((bool,), "true or false"),
    "check": ((bool,), "true or false"),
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
                    detail = messages.CONFIG_REPEATED_KEY
                    raise _Refused(messages.CONFIG_FAILED.format(detail=detail))
                seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Refused("The options were not understood. Run with --help to see them.")


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.chapters", description=__doc__)
    parser.add_argument("lesson", nargs="?", help="lesson folder in the media store")
    parser.add_argument(
        "--duration-s",
        help="video length in seconds; default: the shorter of video and transcript",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="show the plan, change nothing"
    )
    parser.add_argument(
        "--check", action="store_true", help="check chapters.json, read only"
    )
    parser.add_argument("--config", type=Path, help="YAML file of these options")
    return parser


def _read_config(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
        loaded = yaml.load(text, Loader=_Loader)  # noqa: S506 - a SafeLoader subclass
    except _Refused:
        raise
    except Exception:
        # Not only YAMLError: bad tags raise other types, whose text can quote the file.
        raise _Refused(
            messages.CONFIG_FAILED.format(detail=messages.CONFIG_NOT_READABLE)
        ) from None
    if not isinstance(loaded, dict):
        raise _Refused(
            messages.CONFIG_FAILED.format(detail=messages.CONFIG_NOT_MAPPING)
        )
    for key, value in loaded.items():
        if key not in CONFIG_TYPES:
            detail = messages.CONFIG_UNKNOWN_KEY  # the key itself could be a secret
            raise _Refused(messages.CONFIG_FAILED.format(detail=detail))
        types, expected = CONFIG_TYPES[key]
        # bool is an int in Python, so a number option must refuse it explicitly.
        if not isinstance(value, types) or (
            bool not in types and isinstance(value, bool)
        ):
            detail = messages.CONFIG_BAD_VALUE.format(key=key, expected=expected)
            raise _Refused(messages.CONFIG_FAILED.format(detail=detail))
    return loaded


def _duration(value: object) -> float | None:
    if value is None:
        return None
    try:
        seconds = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise _Refused(messages.BAD_DURATION) from None
    if not math.isfinite(seconds) or seconds < 0:
        raise _Refused(messages.BAD_DURATION)
    return seconds


def _lesson(value: object) -> str:
    if not value:
        raise _Refused(messages.NO_LESSON)
    try:
        lesson = check_prefix(value)
    except InvalidKeyError:
        raise _Refused(messages.LESSON_INVALID) from None
    if not lesson or not servable(f"{lesson}/{step.CHAPTERS_FILE}"):
        raise _Refused(messages.LESSON_INVALID)
    return lesson


def _video_length(
    store: MediaStore, lesson: str, runner: Runner | None
) -> float | None:
    """The length of 720p.mp4, or None when there is none or it cannot be read (the manifest step
    reports a broken video)."""
    key = f"{lesson}/720p.mp4"
    if not store.exists(key):
        return None
    try:
        settings = FfmpegSettings.from_env(os.environ)
        with tempfile.TemporaryDirectory(prefix="chapters-") as scratch:
            video = Path(scratch) / "video.mp4"
            store.get_file(key, video)
            used = runner or SubprocessRunner(settings.timeout_seconds)
            return probe(used, settings.ffprobe, video).duration_s
    except TranscodeError:
        return None


def _limit(
    store: MediaStore,
    lesson: str,
    duration: float | None,
    transcript: step.Transcript,
    runner: Runner | None,
) -> tuple[float, str]:
    """No chapter may end after this. The sound can run a few milliseconds past the picture, and
    lesson.json refuses any time past the video's length, so the shorter of the two counts."""
    if duration is not None:
        return duration, messages.LIMIT_FROM_OPTION
    video = _video_length(store, lesson, runner)
    if video is not None and video < transcript.duration_s:
        return video, messages.LIMIT_FROM_VIDEO
    return transcript.duration_s, messages.LIMIT_FROM_TRANSCRIPT


def _dry_run(
    store: MediaStore,
    lesson: str,
    duration: float | None,
    stamp: str,
    runner: Runner | None,
) -> int:
    step.refuse_published(store, lesson)
    transcript = step.read_transcript(store, lesson)
    limit, source = _limit(store, lesson, duration, transcript, runner)
    inputs = step.model_inputs(transcript.segments, limit)
    full = len(step.spoken_segments(transcript.segments))
    condensed = ""
    if len(inputs["segments"]) < full:
        condensed = messages.DRY_RUN_CONDENSED.format(
            full=full, budget=step.input_budget(), variable=step.INPUT_TOKENS_VARIABLE
        )
    target = f"{lesson}/{step.CHAPTERS_FILE}"
    replace = ""
    if store.exists(target):
        replace = messages.DRY_RUN_REPLACE.format(
            trash=step.free_trash_key(store, lesson, stamp)
        )
    print(
        messages.DRY_RUN.format(
            count=len(inputs["segments"]),
            condensed=condensed,
            task=step.TASK,
            limit=limit,
            limit_source=source,
            target=target,
            replace=replace,
        )
    )
    return 0


def _check(
    store: MediaStore, lesson: str, duration: float | None, runner: Runner | None
) -> int:
    target = f"{lesson}/{step.CHAPTERS_FILE}"
    if not store.exists(target):
        print(messages.CHECK_MISSING.format(target=target))
        return 1
    try:
        chapters = json.loads(store.read_bytes(target))
    except ValueError:
        print(messages.CHECK_NOT_JSON.format(target=target))
        return 1
    try:
        limit: float | None
        if duration is None:
            limit, source = _limit(
                store, lesson, None, step.read_transcript(store, lesson), runner
            )
        else:
            limit, source = duration, messages.LIMIT_FROM_OPTION
    except step.StepError:
        limit, source = None, ""
    issues = step.chapter_issues(chapters, limit)
    for issue in issues:
        print(
            messages.CHECK_PROBLEM.format(
                target=target, message=issue.message, hint=issue.fix_hint
            )
        )
    if issues:
        return 1
    if limit is None:
        print(messages.CHECK_OK_NO_LIMIT.format(target=target, count=len(chapters)))
    else:
        print(
            messages.CHECK_OK.format(
                target=target, count=len(chapters), limit=limit, limit_source=source
            )
        )
    return 0


def _connect(url: str) -> Any:
    import psycopg  # only a real run needs the driver

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def _run(
    store: MediaStore,
    lesson: str,
    duration: float | None,
    stamp: str,
    connect: Callable[[str], Any],
    log_calls: bool | None,
    runner: Runner | None,
) -> int:
    step.refuse_published(store, lesson)
    transcript = step.read_transcript(store, lesson)
    limit, _ = _limit(store, lesson, duration, transcript, runner)
    # The call is logged to shared.model_calls (PRD B5.3); without a logger no model is called.
    with model_calls_logged(os.environ, connect, enabled=log_calls):
        chapters = step.draft_chapters(transcript, limit)
    target = f"{lesson}/{step.CHAPTERS_FILE}"
    kept = step.write_chapters(store, lesson, chapters, stamp)
    print(messages.WRITTEN.format(target=target, count=len(chapters)))
    if kept is None:
        print(messages.UNDO_FIRST.format(target=target))
    else:
        print(messages.UNDO_REPLACED.format(trash=kept, target=target))
    return 0


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def main(
    argv: Sequence[str],
    *,
    store: MediaStore | None = None,
    now: Callable[[], str] = _stamp,
    connect: Callable[[str], Any] = _connect,
    log_calls: bool
    | None = None,  # None: log, except in a test run (tests turn it on to check it)
    runner: Runner | None = None,
) -> int:
    try:
        args = _parser().parse_args(list(argv))
        config = _read_config(args.config) if args.config else {}
        dry_run = args.dry_run or config.get("dry-run", False)
        check = args.check or config.get("check", False)
        if dry_run and check:
            raise _Refused(messages.BOTH_MODES)
        lesson = _lesson(args.lesson or config.get("lesson"))
        duration = _duration(
            args.duration_s if args.duration_s is not None else config.get("duration-s")
        )
        if store is None:
            store = create_store(StorageSettings.from_env(os.environ))
        if check:
            return _check(store, lesson, duration, runner)
        if dry_run:
            return _dry_run(store, lesson, duration, now(), runner)
        return _run(store, lesson, duration, now(), connect, log_calls, runner)
    except (_Refused, step.StepError, StorageConfigError, CallLogError) as error:
        print(str(error), file=sys.stderr)
    except StorageError:
        # The error's text can hold paths or bucket details, so it is not shown.
        print(messages.STORE_FAILED, file=sys.stderr)
    except (ModelError, ModelConfigError) as error:
        print(
            messages.MODEL_FAILED.format(error=type(error).__name__, detail=error),
            file=sys.stderr,
        )
    except Exception as error:
        # A crash would exit 1, which means "--check found problems" (OPS-05). Only the type
        # is shown: the text of an unforeseen error can hold paths or spoken words.
        print(messages.UNEXPECTED.format(error=type(error).__name__), file=sys.stderr)
    return 2

"""`python -m video.captions <lesson> [--dry-run | --check] [--config FILE]` (FR-V-04).

Exit codes (design section 6, OPS-05): 0 done or OK, 1 problems found by --check, 2 error.
--config is a YAML file of non-secret options (lesson, dry-run, check); the command line wins over
it (decision 0020). ffmpeg settings and the speech provider come from the environment.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable, Hashable, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import yaml
from model_interface import (
    ModelError,
    PostgresCallLogger,
    configure_call_logger,
    transcribe,
)
from model_interface.config import ConfigError as ModelConfigError
from model_interface.speech_providers import SpeechProvider
from model_interface.transcript import time_errors
from model_interface.validation import b5_validator, first_problem

from video.captions import messages, step
from video.captions.vtt import check_vtt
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

CONFIG_TYPES: dict[str, tuple[type, str]] = {
    "lesson": (str, "text"),
    "dry-run": (bool, "true or false"),
    "check": (bool, "true or false"),
}


class Refused(Exception):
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
                    raise Refused(
                        messages.CONFIG_FAILED.format(
                            detail=messages.CONFIG_REPEATED_KEY
                        )
                    )
                seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text repeats what was typed, which may be a secret pasted by mistake.
        raise Refused(messages.BAD_OPTIONS)


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.captions", description=__doc__)
    parser.add_argument("lesson", nargs="?", help="lesson folder in the media store")
    parser.add_argument(
        "--dry-run", action="store_true", help="show the plan, change nothing"
    )
    parser.add_argument(
        "--check", action="store_true", help="check both files, read only"
    )
    parser.add_argument("--config", type=Path, help="YAML file of these options")
    return parser


def _read_config(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
        loaded = yaml.load(text, Loader=_Loader)  # noqa: S506 - a SafeLoader subclass
    except Refused:
        raise
    except Exception:
        # Not only YAMLError: bad UTF-8 and bad tags raise other types, whose text can quote
        # the file.
        raise Refused(
            messages.CONFIG_FAILED.format(detail=messages.CONFIG_NOT_READABLE)
        ) from None
    if not isinstance(loaded, dict):
        raise Refused(messages.CONFIG_FAILED.format(detail=messages.CONFIG_NOT_MAPPING))
    for name, value in loaded.items():
        if name not in CONFIG_TYPES:
            # The key is not repeated back: it may be a secret pasted by mistake.
            raise Refused(
                messages.CONFIG_FAILED.format(detail=messages.CONFIG_UNKNOWN_KEY)
            )
        kind, words = CONFIG_TYPES[name]
        if not isinstance(value, kind):
            detail = messages.CONFIG_BAD_TYPE.format(key=name, kind=words)
            raise Refused(messages.CONFIG_FAILED.format(detail=detail))
    return loaded


def _options(argv: Sequence[str]) -> tuple[str, bool, bool]:
    args = _parser().parse_args(list(argv))
    config = _read_config(args.config) if args.config else {}
    lesson = args.lesson or config.get("lesson")
    dry_run = args.dry_run or config.get("dry-run", False)
    check = args.check or config.get("check", False)
    if dry_run and check:
        raise Refused(messages.BOTH_MODES)
    if not lesson:
        raise Refused(messages.NO_LESSON)
    try:
        check_prefix(lesson)
    except InvalidKeyError:
        raise Refused(messages.BAD_LESSON) from None
    if not servable(lesson):
        raise Refused(messages.BAD_LESSON)
    return lesson, dry_run, check


def check(store: MediaStore, lesson: str) -> list[str]:
    """Read only: every problem with the two files; [] when both are valid."""
    problems = [
        messages.CHECK_MISSING.format(name=name)
        for name in (step.TRANSCRIPT, step.CAPTIONS)
        if not store.exists(step.key(lesson, name))
    ]
    if store.exists(step.key(lesson, step.TRANSCRIPT)):
        try:
            data = store.read_bytes(step.key(lesson, step.TRANSCRIPT), step.READ_LIMIT)
            document = json.loads(data)
        except (ValueError, StorageError):
            problems.append(messages.CHECK_BAD_JSON)
        else:
            if first_problem(b5_validator(), document) or time_errors(document):
                problems.append(messages.CHECK_BAD_TRANSCRIPT)
    if store.exists(step.key(lesson, step.CAPTIONS)):
        text = store.read_bytes(step.key(lesson, step.CAPTIONS), step.READ_LIMIT)
        problem = check_vtt(text.decode("utf-8", errors="replace"))
        if problem:
            problems.append(messages.CHECK_BAD_VTT.format(problem=problem))
    return problems


def _dry_run(store: MediaStore, lesson: str, env: Mapping[str, str]) -> str:
    step.refuse_unready(store, lesson)
    files = f"{step.TRANSCRIPT} and {step.CAPTIONS}"
    provider = env.get("SPEECH_PROVIDER", "").strip() or "(not set)"
    lines = [messages.DRY_RUN.format(lesson=lesson, provider=provider, files=files)]
    stamp = step.free_stamp(store, lesson, step.utc_stamp())
    old = [
        step.trash_key(lesson, name, stamp)
        for name in (step.TRANSCRIPT, step.CAPTIONS)
        if store.exists(step.key(lesson, name))
    ]
    if old:
        lines.append(messages.DRY_RUN_TRASH.format(keys=", ".join(old)))
    return "\n".join(lines)


def _report(lesson: str, outcome: step.Outcome) -> str:
    lines = [messages.DONE.format(lesson=lesson, cues=outcome.cues)]
    if outcome.no_speech:
        lines.append(messages.NO_SPEECH)
    if outcome.trashed:
        lines.append(messages.TRASHED.format(keys=", ".join(outcome.trashed)))
    return "\n".join(lines)


def _connect(url: str) -> Any:
    import psycopg  # only a real run needs the driver

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def _log_speech_calls(env: Mapping[str, str], connect: Callable[[str], Any]) -> None:
    """Outside a test run `transcribe` refuses to start without a call logger (PRD B5.3). Every call
    goes to shared.model_calls, on a connection of its own: the fields logged are the provider, model,
    time, audio length and cost, never the audio or the words."""
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if not url:
        raise step.CaptionsError(messages.NO_DATABASE)
    try:
        configure_call_logger(PostgresCallLogger(connect(url)))
    except Exception as error:  # noqa: BLE001 - a driver's text can hold the address and password
        raise step.CaptionsError(
            messages.DATABASE_DOWN.format(error=type(error).__name__)
        ) from None


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    store: MediaStore | None = None,
    runner: Runner | None = None,
    provider: SpeechProvider
    | None = None,  # tests only: transcribe() refuses it otherwise
    connect: Callable[[str], Any] = _connect,
) -> int:
    env = os.environ if env is None else env
    try:
        lesson, dry_run, checking = _options(sys.argv[1:] if argv is None else argv)
        store = store or create_store(StorageSettings.from_env(env))
        if checking:
            problems = check(store, lesson)
            print("\n".join(problems) or messages.CHECK_OK.format(lesson=lesson))
            return 1 if problems else 0
        settings = FfmpegSettings.from_env(env)
        if dry_run:
            print(_dry_run(store, lesson, env))
            return 0
        if provider is None:
            _log_speech_calls(env, connect)
        outcome = step.run(
            store, lesson,
            runner=runner or SubprocessRunner(settings.timeout_seconds), settings=settings,
            speech=lambda audio: transcribe(audio, language="en", provider=provider),
        )  # fmt: skip
    except Refused as error:
        print(str(error), file=sys.stderr)
        return 2
    except (step.CaptionsError, TranscodeError, StorageError, StorageConfigError,
            ModelError, ModelConfigError) as error:  # fmt: skip
        # Every one of these says what to do and holds no path, secret or spoken text.
        print(messages.FAILED.format(detail=error), file=sys.stderr)
        return 2
    except Exception as error:
        # A crash would exit 1, which means "--check found problems" (OPS-05). Only the type
        # is shown: the text of an unforeseen error can hold paths or spoken words.
        print(messages.UNEXPECTED.format(error=type(error).__name__), file=sys.stderr)
        return 2
    print(_report(lesson, outcome))
    return 0

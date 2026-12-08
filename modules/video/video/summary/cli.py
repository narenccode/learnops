"""`python -m video.summary <lesson> [--dry-run | --check] [--config FILE]` (FR-V-06).

Exit codes (design section 6, OPS-05): 0 done or OK, 1 problems found by --check, 2 error.
--config is a YAML file of non-secret options; the command line wins over it (decision 0020).
The feature flag FEATURE_SUMMARIES (default false) comes from the environment.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Hashable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

import yaml
from model_interface import ModelError
from model_interface.config import ConfigError as ModelConfigError

from video.storage.base import (
    InvalidKeyError,
    MediaStore,
    StorageError,
    check_prefix,
    servable,
)
from video.storage.config import StorageConfigError, StorageSettings, create_store
from video.summary import messages, step

CONFIG_TYPES: dict[str, type] = {"lesson": str, "dry-run": bool, "check": bool}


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
    parser = _Parser(prog="python -m video.summary", description=__doc__)
    parser.add_argument("lesson", nargs="?", help="lesson folder in the media store")
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--check", action="store_true", help="check, read only")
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
    if not lesson or not servable(f"{lesson}/{step.SUMMARY_FILE}"):
        raise _Refused(messages.LESSON_INVALID)
    return lesson


def _enabled() -> bool:
    value = os.environ.get("FEATURE_SUMMARIES", "").strip().lower()
    if value not in ("", "true", "false"):
        raise _Refused(messages.BAD_FLAG)
    return value == "true"


def _check(store: MediaStore, lesson: str) -> int:
    target = f"{lesson}/{step.SUMMARY_FILE}"
    if not store.exists(target):
        print(messages.CHECK_MISSING.format(target=target))
        return 1
    try:
        text = store.read_bytes(target).decode("utf-8").strip()
    except UnicodeDecodeError:
        text = ""
    ok = 0 < len(text) <= step.MAX_CHARS
    template = messages.CHECK_OK if ok else messages.CHECK_BAD
    print(template.format(target=target, limit=step.MAX_CHARS))
    return 0 if ok else 1


def _run(store: MediaStore, lesson: str, dry_run: bool, stamp: str) -> int:
    step.refuse_published(store, lesson)
    inputs = step.read_inputs(store, lesson)
    target = f"{lesson}/{step.SUMMARY_FILE}"
    if dry_run:
        replace = ""
        if store.exists(target):
            trash = step.free_trash_key(store, lesson, stamp)
            replace = messages.DRY_RUN_REPLACE.format(trash=trash)
        count = len(inputs["segments"])
        print(
            messages.DRY_RUN.format(
                count=count, task=step.TASK, target=target, replace=replace
            )
        )
        return 0
    text = step.draft_summary(inputs)
    step.refuse_published(store, lesson)  # published while the model was running
    kept = step.write_summary(store, lesson, text, stamp)
    print(messages.WRITTEN.format(target=target))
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
) -> int:
    try:
        args = _parser().parse_args(list(argv))
        config = _read_config(args.config) if args.config else {}
        dry_run = args.dry_run or config.get("dry-run", False)
        check = args.check or config.get("check", False)
        if dry_run and check:
            raise _Refused(messages.BOTH_MODES)
        lesson = _lesson(args.lesson or config.get("lesson"))
        enabled = True if check else _enabled()
        if not enabled:
            print(messages.SWITCHED_OFF)
            return 0
        if store is None:
            store = create_store(StorageSettings.from_env(os.environ))
        if check:
            return _check(store, lesson)
        return _run(store, lesson, dry_run, now())
    except (_Refused, step.StepError, StorageConfigError) as error:
        print(str(error), file=sys.stderr)
    except StorageError as error:
        print(messages.STORE_FAILED.format(detail=error), file=sys.stderr)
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

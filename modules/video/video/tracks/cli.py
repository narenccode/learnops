"""`python -m video.tracks FOLDER [--camera FILE] [--screen FILE] [--dry-run | --check] [--config FILE]` (FR-V-02).

FOLDER is the lesson folder (…/courses/<course>/<module>/<lesson>); the files are the uploaded camera and
screen videos. Exit codes (design section 6, OPS-05): 0 done or OK, 1 problems found by --check, 2 error.
Undo: delete camera.mp4 and screen.mp4 from the lesson folder and build the lesson file again.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Hashable, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import yaml

from video.step_audit import NotRecorded, record_start
from video.tracks import messages, step

CONFIG_TYPES: dict[str, type] = {
    "camera": str,
    "screen": str,
    "dry-run": bool,
    "check": bool,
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
        raise _Refused(
            messages.BAD_OPTIONS
        )  # argparse's text can repeat a pasted secret


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.tracks", description=__doc__)
    parser.add_argument("folder", nargs="?", help="the lesson folder")
    parser.add_argument("--camera", help="the uploaded camera video")
    parser.add_argument("--screen", help="the uploaded screen video")
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--check", action="store_true", help="check, read only")
    parser.add_argument("--config", type=Path, help="YAML file of these options")
    return parser


def _read_config(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)  # noqa: S506 - SafeLoader subclass
    except _Refused:
        raise
    except Exception:
        raise _Refused(
            messages.CONFIG_FAILED
        ) from None  # a bad tag's text can quote the file
    if not isinstance(loaded, dict) or not all(
        key in CONFIG_TYPES and type(value) is CONFIG_TYPES[key]
        for key, value in loaded.items()
    ):
        raise _Refused(messages.CONFIG_FAILED)
    return loaded


def _folder(value: object) -> tuple[Path, list[str]]:
    if not value:
        raise _Refused(messages.NO_FOLDER)
    path = Path(str(value))
    parts = list(path.parts)
    if (
        len(parts) < 4
        or parts[-4] != "courses"
        or any(p in ("", "..") for p in parts[-4:])
    ):
        raise _Refused(messages.BAD_FOLDER)
    return path, parts[-4:]


def main(argv: Sequence[str], *, env: Mapping[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    try:
        args = _parser().parse_args(list(argv))
        config = _read_config(args.config) if args.config else {}
        dry_run = args.dry_run or config.get("dry-run", False)
        check = args.check or config.get("check", False)
        if dry_run and check:
            raise _Refused(messages.BOTH_MODES)
        folder, names = _folder(args.folder)
        sources = {
            role: Path(given)
            for role in step.ROLES
            if (given := getattr(args, role) or config.get(role))
        }
        if not sources:
            raise _Refused(messages.NO_TRACKS)
        roles = " and ".join(sources)
        files = " and ".join(step.output_name(role) for role in sources)
        if check or dry_run:
            problems = step.check(sources)
            if check:
                print("\n".join(problems) or messages.CHECK_OK.format(roles=roles))
                return 1 if problems else 0
            if problems:
                raise step.StepError(problems[0])
            print(messages.DRY_RUN.format(roles=roles, files=files))
            return 0
        problems = step.check(sources)
        if (
            problems
        ):  # before the audit entry: a refused file records nothing and changes nothing
            raise step.StepError(problems[0])
        record_start(env, "validate", names)
        step.run(folder, sources)
    except (_Refused, step.StepError, NotRecorded) as error:
        print(str(error), file=sys.stderr)
        return 2
    except Exception as error:
        # A crash would exit 1, which means "--check found problems" (OPS-05). Only the type is shown.
        print(messages.UNEXPECTED.format(error=type(error).__name__), file=sys.stderr)
        return 2
    print(messages.WRITTEN.format(files=files))
    print(messages.UNDO.format(files=files))
    return 0

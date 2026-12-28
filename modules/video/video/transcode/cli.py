"""`python -m video.transcode <source> <lesson-folder>` (PRD OPS-05).

--dry-run shows what would be made and --check says whether the files are there. --config is a YAML
file with source, out-dir, dry-run and check; the command line wins over it (decision 0020). The
ffmpeg settings come from the environment. Exit 0 = done or all present, 1 = --check found files
missing, 2 = error. Undo: delete the three files it names.
"""

import argparse
import os
import sys
from collections.abc import Hashable, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import yaml

from video.step_audit import NotRecorded, record_start

from . import messages
from .config import ConfigError, TranscodeSettings
from .errors import TranscodeError
from .runner import Runner, SubprocessRunner
from .step import expected_names, run_transcode

CONFIG_TYPES: dict[str, type] = {
    "source": str,
    "out-dir": str,
    "dry-run": bool,
    "check": bool,
}


class _Loader(yaml.SafeLoader):
    """SafeLoader that refuses a repeated key: keeping the last value could switch a dry run off."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        seen: set[str] = set()
        for key_node, _ in node.value:
            if isinstance(key_node, yaml.ScalarNode):
                if key_node.value in seen:
                    raise ConfigError(messages.ERR_CONFIG)
                seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise ConfigError(messages.ERR_BAD_OPTIONS)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -m video.transcode",
        description=messages.PROGRAM_HELP,
        allow_abbrev=False,
    )
    parser.add_argument("source", nargs="?", help=messages.HELP_SOURCE)
    parser.add_argument("out_dir", nargs="?", help=messages.HELP_OUT)
    parser.add_argument("--dry-run", action="store_true", help=messages.HELP_DRY_RUN)
    parser.add_argument("--check", action="store_true", help=messages.HELP_CHECK)
    parser.add_argument("--config", type=Path, help=messages.HELP_CONFIG)
    return parser


def read_config_file(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
        loaded = yaml.load(text, Loader=_Loader)  # noqa: S506 - a SafeLoader subclass
    except ConfigError:
        raise
    except Exception:
        # Not only YAMLError: bad tags raise other types, whose text can quote the file.
        raise ConfigError(messages.ERR_CONFIG) from None
    if not isinstance(loaded, dict) or not all(
        key in CONFIG_TYPES and isinstance(value, CONFIG_TYPES[key])
        for key, value in loaded.items()
    ):
        raise ConfigError(messages.ERR_CONFIG)
    return loaded


def _check(settings: TranscodeSettings, out_dir: Path) -> int:
    names = expected_names(settings.lowres_360p)
    missing = [
        n
        for n in names
        if not (out_dir / n).is_file() or (out_dir / n).stat().st_size == 0
    ]
    if missing:
        print(messages.OUT_MISSING.format(names=", ".join(missing)))
        return 1
    print(messages.OUT_PRESENT.format(names=", ".join(names)))
    return 0


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    runner: Runner | None = None,
) -> int:
    try:
        arguments = build_parser().parse_args(argv)
        config = read_config_file(arguments.config) if arguments.config else {}
        dry_run = arguments.dry_run or config.get("dry-run", False)
        check = arguments.check or config.get("check", False)
        if dry_run and check:
            raise TranscodeError(messages.ERR_BOTH_MODES)
        source = arguments.source or config.get("source")
        out_dir = arguments.out_dir or config.get("out-dir")
        if not source or not out_dir:
            raise ConfigError(messages.ERR_NO_PATHS)
        environment = os.environ if env is None else env
        settings = TranscodeSettings.from_env(environment)
        if check:
            return _check(settings, Path(out_dir))
        if not dry_run:
            record_start(environment, "transcode", Path(out_dir).parts)
        result = run_transcode(
            runner or SubprocessRunner(settings.timeout_seconds),
            settings,
            Path(source),
            Path(out_dir),
            dry_run=dry_run,
        )
        template = messages.OUT_WOULD if result.dry_run else messages.OUT_WROTE
        print(template.format(names=", ".join(result.written)))
        return 0
    except (ConfigError, TranscodeError, NotRecorded) as error:
        text = str(error)
    except Exception as error:  # a crash must never look like "files missing" (exit 1)
        text = messages.ERR_UNEXPECTED.format(kind=type(error).__name__)
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

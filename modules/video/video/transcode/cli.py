"""`python -m video.transcode <source> <lesson-folder>` (PRD OPS-05).

--dry-run shows what would be made, --check says whether the files are there, --config reads
NAME=value lines in place of environment variables. Exit 0 = done or all present, 1 = --check found
files missing, 2 = error. Undo: delete the three files it names; the `video remove` command will do
it for a whole lesson when the pipeline exists.
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import messages
from .config import ConfigError, TranscodeSettings
from .errors import TranscodeError
from .runner import Runner, SubprocessRunner
from .step import expected_names, run_transcode

ALLOWED_KEYS = (
    "FFMPEG_PATH",
    "FFPROBE_PATH",
    "FFMPEG_H264_ENCODER",
    "FEATURE_LOWRES_360P",
    "FFMPEG_TIMEOUT_SECONDS",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video transcode", description=messages.PROGRAM_HELP, allow_abbrev=False
    )
    parser.add_argument("source", type=Path, help=messages.HELP_SOURCE)
    parser.add_argument("out_dir", type=Path, help=messages.HELP_OUT)
    parser.add_argument("--dry-run", action="store_true", help=messages.HELP_DRY_RUN)
    parser.add_argument("--check", action="store_true", help=messages.HELP_CHECK)
    parser.add_argument("--config", type=Path, help=messages.HELP_CONFIG)
    return parser


def read_config_file(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise ConfigError(messages.ERR_CONFIG_UNREADABLE) from None
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.partition("=")
        if not separator or not name.strip():
            raise ConfigError(messages.ERR_BAD_CONFIG_LINE)
        if name.strip() not in ALLOWED_KEYS:
            raise ConfigError(messages.ERR_UNKNOWN_SETTING.format(name=name.strip()))
        values[name.strip()] = value.strip()
    return values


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
    arguments = build_parser().parse_args(argv)
    try:
        if arguments.dry_run and arguments.check:
            raise TranscodeError(messages.ERR_BOTH_MODES)
        values = dict(os.environ if env is None else env)
        if arguments.config is not None:
            values.update(read_config_file(arguments.config))
        settings = TranscodeSettings.from_env(values)
        if arguments.check:
            return _check(settings, arguments.out_dir)
        result = run_transcode(
            runner or SubprocessRunner(settings.timeout_seconds),
            settings,
            arguments.source,
            arguments.out_dir,
            dry_run=arguments.dry_run,
        )
        template = messages.OUT_WOULD if result.dry_run else messages.OUT_WROTE
        print(template.format(names=", ".join(result.written)))
        return 0
    except (ConfigError, TranscodeError) as error:
        text = str(error)
    except Exception as error:  # a crash must never look like "files missing" (exit 1)
        text = messages.ERR_UNEXPECTED.format(kind=type(error).__name__)
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

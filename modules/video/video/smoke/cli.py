"""`python -m video.smoke [--check] [--dry-run]`: the result contract is in docs/design/video.md ("video.smoke").

Exit 0 = `pass`, 1 = `fail`, 2 = `not run`. The last line of stdout is always one JSON object; messages for
people go to stderr. `--check` and `--dry-run` run no step.
"""

import argparse
import contextlib
import io
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import NoReturn

from video.smoke import messages
from video.smoke.client import Client, UrllibClient
from video.smoke.report import EXIT, FAIL, NOT_RUN, PASS, Report
from video.smoke.run import Remove, SmokeRun
from video.smoke.settings import SettingError, SmokeSettings


class _BadArguments(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(
        self, message: str
    ) -> None:  # the default would repeat the text that was typed
        raise _BadArguments


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.smoke", add_help=False)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def remove_lesson(env: Mapping[str, str], folder: str) -> bool:
    """The module's own `video remove`: the folder goes to `.trash/removed/` for 30 days (design, section 6)."""
    from video.retention.remove import main as remove_main

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
        io.StringIO()
    ):
        return remove_main([folder], env=env, ask=lambda _prompt: "yes") == 0


def _not_run(detail: str) -> Report:
    report = Report(refused=True)
    report.all_not_run(detail)
    return report


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    client: Client | None = None,
    remove: Remove | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], float] = time.monotonic,
) -> int:
    values = os.environ if env is None else env
    try:
        options = _parser().parse_args(argv)
    except _BadArguments:
        return _finish(_not_run(messages.NOT_RUN_SETTINGS), messages.BAD_ARGUMENTS)
    try:
        settings = SmokeSettings.from_env(values)
    except SettingError as error:
        return _finish(_not_run(messages.NOT_RUN_SETTINGS), str(error))
    if options.check or options.dry_run:
        text = messages.PLAN if options.dry_run else messages.CHECKED
        return _finish(_not_run(messages.NOT_RUN_CHECK), text, exit_code=0)
    report = SmokeRun(
        settings,
        client or UrllibClient(settings.base_url),
        remove or partial(remove_lesson, values),
        sleep,
        now,
    ).run()
    return _finish(report, "")


def _finish(report: Report, text: str, exit_code: int | None = None) -> int:
    if text:
        print(text, file=sys.stderr)
    print(report.to_json())
    return EXIT[report.status] if exit_code is None else exit_code


__all__ = ["FAIL", "NOT_RUN", "PASS", "main"]

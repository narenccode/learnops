"""`python -m grading.smoke [--check] [--dry-run]` (FR-C-08; design row 27, T42).

Exit 0 = `pass`, 1 = `fail`, 2 = `not run`. The last line of stdout is always one JSON object;
messages for people go to stderr. `--check` and `--dry-run` run no step and queue nothing.
Undo: the test only queues one fetch of the harness's course; what that fetch stores is test data,
deleted by the retention command after GRADING_RETENTION_DAYS, or at once with the SQL in the README.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from typing import NoReturn, TextIO

from grading import messages
from grading.smoke.client import Client, UrllibClient
from grading.smoke.report import EXIT, Report
from grading.smoke.run import SmokeRun
from grading.smoke.settings import SettingError, SmokeSettings


class _BadArguments(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    # The default would repeat the text that was typed, which can hold a secret.
    def error(self, message: str) -> NoReturn:
        raise _BadArguments


def _parser() -> _Parser:
    parser = _Parser(prog="python -m grading.smoke", add_help=False)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def _not_run(detail: str) -> Report:
    report = Report(refused=True)
    report.all_not_run(detail)
    return report


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    client: Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], float] = time.monotonic,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err

    def finish(report: Report, text: str, exit_code: int | None = None) -> int:
        if text:
            print(text, file=stderr)
        print(report.to_json(), file=stdout)
        return EXIT[report.status] if exit_code is None else exit_code

    try:
        options = _parser().parse_args(argv)
    except _BadArguments:
        return finish(
            _not_run(messages.SMOKE_NOT_RUN_SETTINGS), messages.SMOKE_BAD_ARGUMENTS
        )
    try:
        settings = SmokeSettings.from_env(os.environ if env is None else env)
    except SettingError as error:
        return finish(_not_run(messages.SMOKE_NOT_RUN_SETTINGS), str(error))
    if options.check or options.dry_run:
        drafts = messages.SMOKE_PLAN_DRAFTS if settings.drafts else ""
        text = (
            messages.SMOKE_PLAN.format(drafts=drafts)
            if options.dry_run
            else messages.SMOKE_CHECKED
        )
        return finish(_not_run(messages.SMOKE_NOT_RUN_CHECK), text, exit_code=0)
    report = SmokeRun(
        settings, client or UrllibClient(settings.base_url), sleep, now
    ).run()
    return finish(report, "")

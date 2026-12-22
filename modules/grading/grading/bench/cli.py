"""`python -m grading.bench` (the design's `model-bench`): the B8.6 comparison study (FR-M-03).

    run --set b8.6 --provider local|hosted --out DIR [--check | --dry-run]
    compare REPORT.json REPORT.json [...] [--out FILE] [--check | --dry-run]

`run` drafts every B8.6 grading item with the provider MODEL_PROVIDER selects (the flag must name
the same one: no silent switch), logs each call to shared.model_calls and writes report.json and
report.md to a new folder. `--dry-run` lists the calls and calls nothing; `--check` checks the set,
the provider and the database and calls nothing. Undo: delete the report folder (the
shared.model_calls rows stay: they are the record of what was called).

`compare` puts finished runs side by side; it reads files and writes only `--out`.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final, TextIO

import model_interface as model
from model_interface import config as model_config

from .. import messages
from ..excerpts import load_excerpt_settings
from ..jobs.queue import SettingsError
from .dataset import SET_DIR, BenchSet, SetError, load_set
from .report import build_report, markdown, read_report, write_report
from .run import Draft, run_items
from .scoring import summarise

EXIT_OK, EXIT_PROBLEMS, EXIT_ERROR = 0, 1, 2
REPO_ROOT: Final = Path(__file__).resolve().parents[4]
Connect = Callable[[str], Any]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m grading.bench")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--set", required=True, choices=["b8.6"])
    run.add_argument("--provider", required=True, choices=list(model_config.PROVIDERS))
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--testdata", type=Path, default=REPO_ROOT / "testdata")
    compare = commands.add_parser("compare")
    compare.add_argument("reports", nargs="+", type=Path)
    compare.add_argument("--out", type=Path)
    for sub in (run, compare):
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--check", action="store_true")
        mode.add_argument("--dry-run", action="store_true")
    return parser


def _out_problem(out: Path, testdata: Path, bench: BenchSet) -> str | None:
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        return messages.BENCH_OUT_NOT_EMPTY.format(path=out)
    results = (testdata / SET_DIR / "results").resolve()
    if not bench.rubric_frozen and out.resolve().is_relative_to(results):
        return messages.BENCH_OUT_RESULTS_NOT_FROZEN
    return None


def _dry_run(bench: BenchSet, out: Path, provider: str, stdout: TextIO) -> int:
    sent = [i for i in bench.items if i.task_input is not None]
    chars = sum(len(i.task_input.model_dump_json()) for i in sent if i.task_input)
    print(
        messages.BENCH_PLAN.format(
            calls=len(sent),
            items=len(bench.items),
            provider=provider,
            tokens=chars // 4,
            out=out,
        ),
        file=stdout,
    )
    for task, why in bench.not_run.items():
        print(messages.BENCH_PLAN_NOT_RUN.format(task=task, why=why), file=stdout)
    if not bench.rubric_frozen:
        print(messages.BENCH_PROVISIONAL_BANNER, file=stdout)
    return EXIT_OK


def _check(
    bench: BenchSet, env: Mapping[str, str], connect: Connect, stdout: TextIO
) -> int:
    ok = True
    print(messages.BENCH_CHECK_SET.format(items=len(bench.items)), file=stdout)
    try:
        provider = model.get_provider()
        print(messages.BENCH_CHECK_PROVIDER_OK.format(name=provider.name), file=stdout)
    except (model.ModelError, model_config.ConfigError) as error:  # our own messages
        ok = False
        print(messages.BENCH_CHECK_PROVIDER_FAIL.format(error=str(error)), file=stdout)
    url = env.get("GRADING_DATABASE_URL", "")
    if not url:
        ok = False
        print(messages.BENCH_NO_DATABASE, file=stdout)
    else:
        try:
            connect(url).close()
            print(messages.BENCH_CHECK_DATABASE_OK, file=stdout)
        except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
            ok = False
            print(
                messages.BENCH_DATABASE_DOWN.format(kind=type(error).__name__),
                file=stdout,
            )
    print(messages.BENCH_NOTE_SPEND_CAP, file=stdout)
    print(
        messages.BENCH_CHECK_RUBRIC.format(
            state="frozen"
            if bench.rubric_frozen
            else "NOT frozen (reports are provisional)"
        ),
        file=stdout,
    )
    return EXIT_OK if ok else EXIT_PROBLEMS


def _logger_ready(env: Mapping[str, str], connect: Connect, stderr: TextIO) -> bool:
    if model_config.ENV_VARIABLE in env and env[model_config.ENV_VARIABLE] == "test":
        return True  # a test run logs to the in-memory test logger
    url = env.get("GRADING_DATABASE_URL", "")
    if not url:
        print(messages.BENCH_NO_DATABASE, file=stderr)
        return False
    try:
        model.configure_call_logger(model.PostgresCallLogger(connect(url)))
        # The hosted spend cap reads the recorded spend on another connection of its own (design §4.2).
        model.configure_spend_source(model.PostgresSpendSource(connect(url)))
    except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
        print(
            messages.BENCH_DATABASE_DOWN.format(kind=type(error).__name__), file=stderr
        )
        return False
    return True


def _run(
    args: argparse.Namespace,
    env: Mapping[str, str],
    connect: Connect,
    draft: Draft | None,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    selected = env.get("MODEL_PROVIDER", "").strip()
    if selected != args.provider:
        print(
            messages.BENCH_PROVIDER_MISMATCH.format(
                flag=args.provider, env=selected or "unset"
            ),
            file=stderr,
        )
        return EXIT_ERROR
    try:
        bench = load_set(args.testdata, load_excerpt_settings(env))
    except (SetError, SettingsError) as error:
        print(str(error), file=stderr)
        return EXIT_ERROR
    problem = _out_problem(args.out, args.testdata, bench)
    if problem:
        print(problem, file=stderr)
        return EXIT_ERROR
    if args.dry_run:
        return _dry_run(bench, args.out, args.provider, stdout)
    if args.check:
        return _check(bench, env, connect, stdout)
    if not _logger_ready(env, connect, stderr):
        return EXIT_ERROR
    results, seen = run_items(bench.items, draft) if draft else run_items(bench.items)
    summary = summarise(results)
    write_report(args.out, build_report(bench, args.provider, seen, summary, results))
    print(
        messages.BENCH_DONE.format(
            drafted=summary.drafted,
            items=summary.items,
            out=args.out,
            failures=summary.transport_failures,
        ),
        file=stdout,
    )
    return EXIT_OK


def _compare(args: argparse.Namespace, stdout: TextIO, stderr: TextIO) -> int:
    try:
        reports = [read_report(path) for path in args.reports]
    except ValueError as error:
        print(str(error), file=stderr)
        return EXIT_ERROR
    versions = {r["run"]["prompt_version"] for r in reports}
    if len(versions) > 1:
        # Module rule 7: the same prompts for every provider.
        print(
            messages.BENCH_COMPARE_PROMPTS.format(
                versions=", ".join(map(str, versions))
            ),
            file=stderr,
        )
        return EXIT_PROBLEMS
    if args.check:
        print(messages.BENCH_COMPARE_OK.format(count=len(reports)), file=stdout)
        return EXIT_OK
    text = markdown(reports)
    if args.out and not args.dry_run:
        if args.out.exists():
            print(messages.BENCH_OUT_NOT_EMPTY.format(path=args.out), file=stderr)
            return EXIT_ERROR
        args.out.write_text(text, encoding="utf-8")
    print(text, file=stdout, end="")
    return EXIT_OK


def main(
    argv: Sequence[str],
    env: Mapping[str, str] | None = None,
    connect: Connect | None = None,
    draft: Draft | None = None,
    stdout: TextIO = sys.stdout,
    stderr: TextIO = sys.stderr,
) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_ERROR if stop.code else EXIT_OK
    env = os.environ if env is None else env
    if connect is None:
        from ..worker import connect_database

        connect = connect_database
    if args.command == "compare":
        return _compare(args, stdout, stderr)
    return _run(args, env, connect, draft, stdout, stderr)

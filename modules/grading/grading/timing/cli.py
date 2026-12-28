"""`python -m grading.timing` (design §11.2, Q46; PRD G-4, acceptance A2): the timed grading study.

    FILE.csv [--plan PLAN.csv] [--out REPORT.md] [--check | --dry-run]

Reads the recording sheet (recording sheet v2, see sheet.py), pairs the valid manual and valid assisted attempt of
each submission, and prints the median times, the reduction, a 95 % interval and the counterbalance. The assigned
order comes from `--plan` (`submission,first`); the actual order comes from the start times. `--check` only
validates the sheet and prints every problem; `--dry-run` prints the report and writes nothing.
It never contacts Moodle, the database or a model. Undo: delete the report file.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from .. import messages
from .sheet import SheetError, read_plan, read_sheet
from .stats import TARGET_REDUCTION, Figures, figures, pair_rows

EXIT_OK, EXIT_PROBLEMS, EXIT_ERROR = 0, 1, 2


def _minutes(seconds: float) -> str:
    return f"{seconds / 60:.1f}"


def _percent(share: float) -> str:
    return f"{share * 100:.0f} %"


def _order_lines(f: Figures) -> list[str]:
    lines: list[str] = []
    if f.plan_given:
        for label, value, count in (
            (
                "manual first",
                f.reduction_assigned_manual_first,
                f.assigned_manual_first,
            ),
            (
                "assisted first",
                f.reduction_assigned_assisted_first,
                f.assigned_assisted_first,
            ),
        ):
            if value is not None:
                lines.append(
                    messages.TIMING_BY_ASSIGNED.format(
                        order=label, reduction=_percent(value), count=count
                    )
                )
    else:
        lines.append(messages.TIMING_NO_PLAN)
    for label, value, count in (
        ("manual first", f.reduction_manual_first, f.manual_first),
        ("assisted first", f.reduction_assisted_first, f.assisted_first),
    ):
        if value is not None:
            lines.append(
                messages.TIMING_BY_ORDER.format(
                    order=label, reduction=_percent(value), count=count
                )
            )
    if f.plan_given:
        lines.append(
            messages.TIMING_DIFFERING.format(names=", ".join(f.differing))
            if f.differing
            else messages.TIMING_SAME_ORDER
        )
    return lines


def _attempt_lines(f: Figures) -> list[str]:
    """Exposure, reruns, mentors and the invalid attempts: what the pairs do not show on their own."""
    lines: list[str] = []
    if f.exposed_pairs:
        without = (
            messages.TIMING_EXPOSURE_WITHOUT.format(
                reduction=_percent(f.reduction_without_exposed),
                pairs=f.pairs - f.exposed_pairs,
            )
            if f.reduction_without_exposed is not None
            else messages.TIMING_EXPOSURE_NONE_LEFT
        )
        lines.append(
            messages.TIMING_EXPOSURE.format(count=f.exposed_pairs, without=without)
        )
    else:
        lines.append(messages.TIMING_NO_EXPOSURE)
    if f.rerun_pairs:
        lines.append(messages.TIMING_RERUNS.format(count=f.rerun_pairs))
    lines.append(
        messages.TIMING_MENTORS.format(
            same=f.same_mentor_pairs, different=f.different_mentor_pairs
        )
    )
    if f.invalid:
        lines.append(messages.TIMING_INVALID_HEADER)
        lines += [
            messages.TIMING_INVALID_ROW.format(
                submission=i.submission,
                mode=i.mode,
                attempt=i.attempt,
                reason=i.reason,
                authorised_by=i.authorised_by,
            )
            for i in f.invalid
        ]
    return lines


def report_text(f: Figures, notes: list[str]) -> str:
    lines = [messages.TIMING_TITLE, messages.TIMING_LAYOUT, ""]
    lines.append(
        messages.TIMING_SUMMARY.format(
            pairs=f.pairs,
            manual=_minutes(f.manual_median),
            assisted=_minutes(f.assisted_median),
            reduction=_percent(f.reduction),
            target=_percent(TARGET_REDUCTION),
        )
    )
    verdict = messages.TIMING_MET if f.meets_target else messages.TIMING_NOT_MET
    lines.append(verdict.format(target=_percent(TARGET_REDUCTION)))
    if f.interval is not None:
        low, high = f.interval
        lines.append(
            messages.TIMING_INTERVAL.format(low=_percent(low), high=_percent(high))
        )
        if low < TARGET_REDUCTION <= f.reduction:
            lines.append(messages.TIMING_INTERVAL_BELOW_TARGET)
    else:
        lines.append(messages.TIMING_NO_INTERVAL)
    if f.counterbalanced:
        lines.append(
            messages.TIMING_BALANCED.format(m=f.manual_first, a=f.assisted_first)
        )
    else:
        lines.append(
            messages.TIMING_NOT_BALANCED.format(m=f.manual_first, a=f.assisted_first)
        )
    lines += _order_lines(f)
    lines += _attempt_lines(f)
    lines.append(
        messages.TIMING_IDLE.format(gaps=f.idle_gaps, minutes=_minutes(f.idle_seconds))
    )
    if f.machine_median is not None:
        lines.append(
            messages.TIMING_MACHINE.format(
                minutes=_minutes(f.machine_median), count=f.machine_count
            )
        )
    if notes:
        lines += ["", messages.TIMING_LEFT_OUT]
        lines += [f"- {note}" for note in notes]
    lines += ["", messages.TIMING_PROVISIONAL]
    return "\n".join(lines) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m grading.timing")
    parser.add_argument("sheet", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    return parser


def main(
    argv: Sequence[str],
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    out, err = stdout or sys.stdout, stderr or sys.stderr
    args = _parser().parse_args(list(argv))
    if args.out is not None and args.out.exists():
        print(messages.TIMING_OUT_EXISTS.format(path=args.out), file=err)
        return EXIT_ERROR
    try:
        rows, problems = read_sheet(args.sheet)
    except SheetError as error:
        print(error, file=err)
        return EXIT_ERROR
    plan: dict[str, str] | None = None
    if args.plan is not None:
        try:
            plan, plan_problems = read_plan(args.plan)
        except SheetError as error:
            print(error, file=err)
            return EXIT_ERROR
        problems = [*problems, *plan_problems]
    pairs, left_out = pair_rows(rows, plan)
    if args.check:
        for problem in [*problems, *left_out]:
            print(problem, file=err)
        if problems or left_out or not pairs:
            if not pairs:
                print(messages.TIMING_NO_PAIRS, file=err)
            return EXIT_PROBLEMS
        print(
            messages.TIMING_CHECK_OK.format(rows=len(rows), pairs=len(pairs)), file=out
        )
        return EXIT_OK
    if not pairs:
        for problem in [*problems, *left_out]:
            print(problem, file=err)
        print(messages.TIMING_NO_PAIRS, file=err)
        return EXIT_PROBLEMS
    text = report_text(figures(rows, pairs), [*problems, *left_out])
    print(text, file=out, end="")
    if args.dry_run:
        print(messages.TIMING_DRY_RUN, file=out)
    elif args.out is not None:
        args.out.write_text(text, encoding="utf-8")
        print(messages.TIMING_WROTE.format(path=args.out), file=out)
    return EXIT_OK

"""The recording sheet of the timed study (design §11.2, Q46): recording sheet v2, one CSV row per grading attempt.

Columns: mentor, submission, mode (manual|assisted), session (1|2, the sitting), attempt (1, 2, ...), status
(valid|invalid), reason and authorised_by (both empty for a valid attempt), start and end (ISO 8601 date and
time), idle_gaps, idle_seconds, and optionally machine_seconds. A mentor is a label such as `mentor-01`, never a
name; a submission is its B8.4 id such as `s001`. The sheet holds no submission text. The protocol is
`docs/grading-timing-protocol.md`, section 4.

The plan (the assigned order) is a second, small file: `submission,first`, written before session 1.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from .. import messages

REQUIRED: Final = (
    "mentor",
    "submission",
    "mode",
    "session",
    "attempt",
    "status",
    "reason",
    "authorised_by",
    "start",
    "end",
    "idle_gaps",
    "idle_seconds",
)
OPTIONAL: Final = ("machine_seconds",)
# The columns of the older nine-column sheet, to tell it from a sheet that has lost a column.
OLD_LAYOUT: Final = (
    "mentor",
    "submission",
    "mode",
    "session",
    "start",
    "end",
    "idle_gaps",
    "idle_seconds",
)
NEW_COLUMNS: Final = ("attempt", "status", "reason", "authorised_by")
MODES: Final = ("manual", "assisted")
STATUSES: Final = ("valid", "invalid")
REASONS: Final = ("tool-failed", "draft-missing", "saw-draft-first", "interrupted")
IDLE_GAP_SECONDS: Final = (
    180  # Q46: a gap over 3 minutes between events is not working time
)
MAX_SHEET_BYTES: Final = 1_000_000
# Labels and ids only: the sheet must never hold a name or text from a submission (protocol, section 4).
LABEL: Final = re.compile(r"[a-z][a-z0-9-]{0,31}")
SUBMISSION_ID: Final = re.compile(r"s\d{3}")


class SheetError(Exception):
    """The sheet cannot be read at all; the message says what to do."""


@dataclass(frozen=True)
class Row:
    line: int
    mentor: str
    submission: str
    mode: str
    session: int
    attempt: int
    status: str
    reason: str
    authorised_by: str
    start: datetime
    active_seconds: float
    idle_gaps: int
    idle_seconds: float
    machine_seconds: float | None


def _number(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return (
        value if value == value and value not in (float("inf"), float("-inf")) else None
    )


def _attempt_rules(
    raw: dict[str, str], mentor: str, bad: _Report
) -> tuple[str, str, str, int]:
    """The attempt number, the status, the reason and who authorised: what makes an attempt valid or not."""
    attempt_text = (raw.get("attempt") or "").strip()
    attempt = (
        int(attempt_text) if attempt_text.isdigit() and int(attempt_text) > 0 else 0
    )
    if attempt == 0:
        bad(messages.TIMING_WHY_ATTEMPT)
    status = (raw.get("status") or "").strip().lower()
    reason = (raw.get("reason") or "").strip().lower()
    authorised_by = (raw.get("authorised_by") or "").strip()
    if status not in STATUSES:
        bad(messages.TIMING_WHY_STATUS)
    elif status == "valid":
        if reason or authorised_by:
            bad(messages.TIMING_WHY_VALID_HAS_REASON)
    else:
        if reason not in REASONS:
            bad(messages.TIMING_WHY_REASON.format(reasons=", ".join(REASONS)))
        if not authorised_by:
            bad(messages.TIMING_WHY_AUTHORISER)
        elif authorised_by == mentor:
            bad(messages.TIMING_WHY_SELF_AUTHORISED)
        elif not LABEL.fullmatch(authorised_by):
            bad(messages.TIMING_WHY_LABEL.format(field="authorised_by"))
    return status, reason, authorised_by, attempt


class _Report:
    """Collects the problems of one row, each with its line."""

    def __init__(self, line: int) -> None:
        self.line = line
        self.problems: list[str] = []

    def __call__(self, why: str) -> None:
        self.problems.append(
            messages.TIMING_ROW_PROBLEM.format(line=self.line, why=why)
        )


def _parse_row(line: int, raw: dict[str, str]) -> tuple[Row | None, list[str]]:
    bad = _Report(line)
    mentor = (raw.get("mentor") or "").strip()
    submission = (raw.get("submission") or "").strip()
    mode = (raw.get("mode") or "").strip().lower()
    if not mentor or not submission:
        bad(messages.TIMING_WHY_EMPTY_LABEL)
    else:
        if not LABEL.fullmatch(mentor):
            bad(messages.TIMING_WHY_LABEL.format(field="mentor"))
        if not SUBMISSION_ID.fullmatch(submission):
            bad(messages.TIMING_WHY_SUBMISSION)
    if mode not in MODES:
        bad(messages.TIMING_WHY_MODE)
    session_text = (raw.get("session") or "").strip()
    if session_text not in ("1", "2"):
        bad(messages.TIMING_WHY_SESSION)
    status, reason, authorised_by, attempt = _attempt_rules(raw, mentor, bad)
    try:
        start = datetime.fromisoformat((raw.get("start") or "").strip())
        end = datetime.fromisoformat((raw.get("end") or "").strip())
    except ValueError:
        bad(messages.TIMING_WHY_TIME)
        return None, bad.problems
    if (start.tzinfo is None) != (end.tzinfo is None):
        bad(messages.TIMING_WHY_ZONE)
        return None, bad.problems
    elapsed = (end - start).total_seconds()
    if elapsed <= 0:
        bad(messages.TIMING_WHY_ORDER)
    gaps_text = (raw.get("idle_gaps") or "").strip()
    gaps = int(gaps_text) if gaps_text.isdigit() else -1
    idle = _number((raw.get("idle_seconds") or "").strip())
    if gaps < 0 or idle is None or idle < 0:
        bad(messages.TIMING_WHY_IDLE_NUMBER)
        return None, bad.problems
    if idle < gaps * IDLE_GAP_SECONDS:
        bad(messages.TIMING_WHY_IDLE_SHORT.format(gaps=gaps, seconds=IDLE_GAP_SECONDS))
    if elapsed > 0 and idle >= elapsed:
        bad(messages.TIMING_WHY_IDLE_ALL)
    machine: float | None = None
    machine_text = (raw.get("machine_seconds") or "").strip()
    if machine_text:
        machine = _number(machine_text)
        if machine is None or machine < 0:
            bad(messages.TIMING_WHY_MACHINE)
    if bad.problems:
        return None, bad.problems
    return (
        Row(
            line,
            mentor,
            submission,
            mode,
            int(session_text),
            attempt,
            status,
            reason,
            authorised_by,
            start,
            elapsed - idle,
            gaps,
            idle,
            machine,
        ),
        [],
    )


def _read_text(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_SHEET_BYTES:
            raise SheetError(
                messages.TIMING_SHEET_TOO_BIG.format(path=path, limit=MAX_SHEET_BYTES)
            )
        return path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise SheetError(
            messages.TIMING_SHEET_UNREADABLE.format(
                path=path, error=type(error).__name__
            )
        ) from error
    except UnicodeDecodeError as error:
        raise SheetError(messages.TIMING_SHEET_NOT_TEXT.format(path=path)) from error


@dataclass(frozen=True)
class Sheet:
    rows: list[Row]
    row_problems: list[
        str
    ]  # a row that was dropped: the figures would change, so they are not printed
    warnings: list[str]  # an unknown column: ignored and reported


def read_sheet_full(path: Path) -> Sheet:
    """The valid rows, the problems of the rows left out, and the warnings; raises SheetError when the file cannot be used."""
    text = _read_text(path)
    reader = csv.DictReader(text.splitlines())
    header = tuple(reader.fieldnames or ())
    missing = [name for name in REQUIRED if name not in header]
    unknown = [name for name in header if name not in REQUIRED + OPTIONAL]
    if missing:
        older = all(name in header for name in OLD_LAYOUT) and not any(
            name in header for name in NEW_COLUMNS
        )
        if older:
            raise SheetError(messages.TIMING_SHEET_OLD_LAYOUT)
        raise SheetError(
            messages.TIMING_SHEET_COLUMNS.format(missing=", ".join(missing))
        )
    rows: list[Row] = []
    row_problems: list[str] = []
    warnings = (
        [messages.TIMING_UNKNOWN_COLUMNS.format(names=", ".join(unknown))]
        if unknown
        else []
    )
    for line, raw in enumerate(reader, start=2):
        row, problems = _parse_row(
            line, {k: v for k, v in raw.items() if isinstance(k, str)}
        )
        row_problems.extend(problems)
        if row is not None:
            rows.append(row)
    if not rows and not row_problems and not warnings:
        raise SheetError(messages.TIMING_SHEET_EMPTY.format(path=path))
    return Sheet(rows, row_problems, warnings)


def read_sheet(path: Path) -> tuple[list[Row], list[str]]:
    """The valid rows and every problem and warning found (the warnings first)."""
    sheet = read_sheet_full(path)
    return sheet.rows, [*sheet.warnings, *sheet.row_problems]


def read_plan(path: Path) -> tuple[dict[str, str], list[str]]:
    """The assigned order: submission id -> the mode to do first, and every problem found."""
    reader = csv.DictReader(_read_text(path).splitlines())
    header = tuple(reader.fieldnames or ())
    missing = [name for name in ("submission", "first") if name not in header]
    if missing:
        raise SheetError(
            messages.TIMING_PLAN_COLUMNS.format(missing=", ".join(missing))
        )
    plan: dict[str, str] = {}
    lines: dict[str, int] = {}
    problems: list[str] = []
    for line, raw in enumerate(reader, start=2):
        submission = (raw.get("submission") or "").strip()
        first = (raw.get("first") or "").strip().lower()
        why = ""
        if not submission:
            why = messages.TIMING_PLAN_WHY_EMPTY
        elif not SUBMISSION_ID.fullmatch(submission):
            why = messages.TIMING_PLAN_WHY_ID
        elif first not in MODES:
            why = messages.TIMING_PLAN_WHY_FIRST
        elif submission in plan:
            why = messages.TIMING_PLAN_WHY_DUPLICATE.format(
                submission=submission, first=lines[submission]
            )
        if why:
            problems.append(messages.TIMING_PLAN_PROBLEM.format(line=line, why=why))
            continue
        plan[submission] = first
        lines[submission] = line
    if not plan and not problems:
        raise SheetError(messages.TIMING_PLAN_EMPTY.format(path=path))
    return plan, problems

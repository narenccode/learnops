"""The recording sheet of the timed study (design §11.2, Q46): one CSV row per timed submission.

Columns: mentor, submission, mode (manual|assisted), session (1|2), start, end (ISO 8601 date and time),
idle_gaps, idle_seconds, and optionally machine_seconds. A mentor is a label such as `mentor-01`, never
a name; a submission is its B8.4 id such as `s001`. The sheet holds no submission text.
"""

from __future__ import annotations

import csv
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
    "start",
    "end",
    "idle_gaps",
    "idle_seconds",
)
OPTIONAL: Final = ("machine_seconds",)
MODES: Final = ("manual", "assisted")
IDLE_GAP_SECONDS: Final = (
    180  # Q46: a gap over 3 minutes between events is not working time
)
MAX_SHEET_BYTES: Final = 1_000_000


class SheetError(Exception):
    """The sheet cannot be read at all; the message says what to do."""


@dataclass(frozen=True)
class Row:
    line: int
    mentor: str
    submission: str
    mode: str
    session: int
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


def _parse_row(line: int, raw: dict[str, str]) -> tuple[Row | None, list[str]]:
    problems: list[str] = []

    def bad(why: str) -> None:
        problems.append(messages.TIMING_ROW_PROBLEM.format(line=line, why=why))

    mentor = (raw.get("mentor") or "").strip()
    submission = (raw.get("submission") or "").strip()
    mode = (raw.get("mode") or "").strip().lower()
    if not mentor or not submission:
        bad(messages.TIMING_WHY_EMPTY_LABEL)
    if mode not in MODES:
        bad(messages.TIMING_WHY_MODE)
    session_text = (raw.get("session") or "").strip()
    if session_text not in ("1", "2"):
        bad(messages.TIMING_WHY_SESSION)
    try:
        start = datetime.fromisoformat((raw.get("start") or "").strip())
        end = datetime.fromisoformat((raw.get("end") or "").strip())
    except ValueError:
        bad(messages.TIMING_WHY_TIME)
        return None, problems
    if (start.tzinfo is None) != (end.tzinfo is None):
        bad(messages.TIMING_WHY_ZONE)
        return None, problems
    elapsed = (end - start).total_seconds()
    if elapsed <= 0:
        bad(messages.TIMING_WHY_ORDER)
    gaps_text = (raw.get("idle_gaps") or "").strip()
    gaps = int(gaps_text) if gaps_text.isdigit() else -1
    idle = _number((raw.get("idle_seconds") or "").strip())
    if gaps < 0 or idle is None or idle < 0:
        bad(messages.TIMING_WHY_IDLE_NUMBER)
        return None, problems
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
    if problems:
        return None, problems
    return (
        Row(
            line,
            mentor,
            submission,
            mode,
            int(session_text),
            elapsed - idle,
            gaps,
            idle,
            machine,
        ),
        problems,
    )


def read_sheet(path: Path) -> tuple[list[Row], list[str]]:
    """The valid rows and every problem found; raises SheetError when the file cannot be used."""
    try:
        if path.stat().st_size > MAX_SHEET_BYTES:
            raise SheetError(
                messages.TIMING_SHEET_TOO_BIG.format(path=path, limit=MAX_SHEET_BYTES)
            )
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise SheetError(
            messages.TIMING_SHEET_UNREADABLE.format(
                path=path, error=type(error).__name__
            )
        ) from error
    except UnicodeDecodeError as error:
        raise SheetError(messages.TIMING_SHEET_NOT_TEXT.format(path=path)) from error
    reader = csv.DictReader(text.splitlines())
    header = tuple(reader.fieldnames or ())
    missing = [name for name in REQUIRED if name not in header]
    unknown = [name for name in header if name not in REQUIRED + OPTIONAL]
    if missing:
        raise SheetError(
            messages.TIMING_SHEET_COLUMNS.format(missing=", ".join(missing))
        )
    rows: list[Row] = []
    problems: list[str] = []
    if unknown:
        problems.append(
            messages.TIMING_UNKNOWN_COLUMNS.format(names=", ".join(unknown))
        )
    for line, raw in enumerate(reader, start=2):
        row, row_problems = _parse_row(
            line, {k: v for k, v in raw.items() if isinstance(k, str)}
        )
        problems.extend(row_problems)
        if row is not None:
            rows.append(row)
    if not rows and not problems:
        raise SheetError(messages.TIMING_SHEET_EMPTY.format(path=path))
    return rows, problems

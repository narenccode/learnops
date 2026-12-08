"""The B1.3 marking table: a `Check` cell parser and a strict table reader (PRD B1.3, EXT-09).

One parser for everyone: the Course Checker uses it for CK-09, the grading assistant reads the same
result, and nobody writes a second one (PRD EXT-09). It takes text and returns data. It reads no
file, makes no network call and is not part of `validate_package`: that validator still lists the
marking table as not checked. Wiring it in is CK-09 work (Release 1).

Two functions:

* `parse_check_cell` reads one `Check` cell. Its results are exactly those of the shared vectors in
  `contracts/test-vectors/check-cells.v1.json`.
* `read_marking_table` reads the exact table form of B1.3 and nothing else. A table that is outside
  that form is refused with a reason and is never repaired (`docs/design/grading.md` §4.3b).

B1.3 leaves some details open. This module makes one choice for each and says so here and in
`docs/traceability.md`, so that a later decision changes one place:

* the first failing check in cell order is the one reported;
* the em dash mixed with other checks is an unknown name;
* a cell of only spaces or tabs is blank; a no-break space is not a space;
* the name is the text before the first `:` and is not trimmed, so `word_count :200` is an unknown name;
* the arguments of `repo_file`, `command` and `repo_clone` are not validated (B1.3 does not define them);
* a table row has four cells split on `|`, with no escape for a `|` inside a cell;
* `Points` is a whole number written with the digits 0 to 9, at most 9 digits (a longer value is refused);
* LF, CRLF and CR end a line, as for the README rules of B1.3;
* every marker pair counts, also one inside a fenced code block, so a second pair is refused.

Not here: criterion keys (slugs), a table hash, the HTML form (see `marking_table_html.py`),
and the counting and matching rules of `word_count` and `readme_sections` (they decide how a
submission is checked, not how a cell is read).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from . import messages

KNOWN_CHECKS: tuple[str, ...] = (
    "repo_clone",
    "repo_file",
    "readme_sections",
    "command",
    "http_ok",
    "word_count",
)
"""The six check names of PRD C3.5 (checked against the PRD text by a test)."""

NO_CHECK = (
    "—"  # the em dash: a cell of only this means mentor judgement, no machine check
)
HTTP_OK_FIELDS: tuple[str, ...] = ("demo_url",)
RULE = "CK-09"

START_MARKER = "<!-- marking-table v1 -->"
END_MARKER = "<!-- /marking-table -->"
HEADER_CELLS: tuple[str, ...] = ("Criterion", "Points", "Full marks when", "Check")

_SPACES = (
    " \t"  # B1.3 says "spaces"; a tab is the only addition, a no-break space is not one
)
_LINE_END = re.compile(r"\r\n|\n|\r")
_ASCII_DIGITS = re.compile(r"[0-9]+")
MAX_POINTS_DIGITS = (
    9  # a longer value is refused: int() of thousands of digits raises in Python
)
_SEPARATOR_CELL = re.compile(r"-{3,}")


# --- the Check cell -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Check:
    """One check of a cell: its name, and the text after the first `:` (None when there is no `:`)."""

    name: str
    argument: str | None


@dataclass(frozen=True)
class CheckProblem:
    """Why a `Check` cell fails validation (CK-09). `check` names the failing check; it is the empty
    string when the failing piece is an empty check. `code` is a stable short name for callers."""

    rule: str
    check: str
    code: str
    message: str
    fix_hint: str


@dataclass(frozen=True)
class CheckCell:
    """`checks`: the checks in cell order. `none`: a blank cell or only the em dash (no machine
    check). `invalid`: the cell fails validation and `problem` says why."""

    kind: Literal["checks", "none", "invalid"]
    checks: tuple[Check, ...] = ()
    problem: CheckProblem | None = None


def _problem(
    check: str, code: str, template: tuple[str, str], **values: str
) -> CheckProblem:
    message, hint = template
    return CheckProblem(
        rule=RULE,
        check=check,
        code=code,
        message=message.format(check=check, **values),
        fix_hint=hint.format(check=check, **values),
    )


def _argument_problem(name: str, argument: str | None) -> CheckProblem | None:
    """The problem with one check, or None. Only formats B1.3 defines are validated."""
    if name not in KNOWN_CHECKS:
        return _problem(
            name, "check_unknown", messages.CHECK_UNKNOWN, known=", ".join(KNOWN_CHECKS)
        )
    if name == "word_count":
        if argument is None:
            return _problem(
                name,
                "check_argument_missing",
                messages.CHECK_ARGUMENT_MISSING,
                example="word_count:200",
            )
        # Digits 0-9 only, and a value of at least 1 (a digit other than 0). No int(): a long run of
        # digits would raise in Python's integer-string limit.
        if not _ASCII_DIGITS.fullmatch(argument) or all(c == "0" for c in argument):
            return _problem(
                name,
                "word_count_argument",
                messages.CHECK_WORD_COUNT,
                argument=argument,
            )
    elif name == "http_ok":
        if argument is None:
            return _problem(
                name,
                "check_argument_missing",
                messages.CHECK_ARGUMENT_MISSING,
                example="http_ok:demo_url",
            )
        if argument not in HTTP_OK_FIELDS:
            return _problem(
                name, "http_ok_field", messages.CHECK_HTTP_OK, argument=argument
            )
    elif name == "readme_sections":
        if argument is None:
            return _problem(
                name,
                "check_argument_missing",
                messages.CHECK_ARGUMENT_MISSING,
                example="readme_sections:Setup,Usage",
            )
        if argument == "":
            return _problem(
                name, "readme_sections_empty", messages.CHECK_SECTIONS_EMPTY
            )
        if any(part.strip(_SPACES) == "" for part in argument.split(",")):
            return _problem(
                name,
                "readme_sections_empty_name",
                messages.CHECK_SECTIONS_NAME,
                argument=argument,
            )
    return None  # repo_clone, repo_file and command: arguments not defined in v1, passed on as they are


def parse_check_cell(cell: str) -> CheckCell:
    """Read one `Check` cell (PRD B1.3 "Check formats (v1)")."""
    text = cell.strip(_SPACES)
    if text in ("", NO_CHECK):
        return CheckCell("none")
    checks: list[Check] = []
    for piece in text.split(";"):
        piece = piece.strip(_SPACES)
        if piece == "":  # a leading, doubled or trailing ';' leaves an empty check
            return CheckCell(
                "invalid", (), _problem("", "check_empty", messages.CHECK_EMPTY)
            )
        name, colon, rest = piece.partition(":")
        argument = rest.strip(_SPACES) if colon else None
        problem = _argument_problem(name, argument)
        if problem is not None:
            return CheckCell("invalid", (), problem)
        checks.append(Check(name, argument))
    return CheckCell("checks", tuple(checks))


# --- the table ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Criterion:
    name: str
    points: int
    full_marks_when: str
    checks: tuple[Check, ...]  # empty when the Check cell is blank or only the em dash


@dataclass(frozen=True)
class TableProblem:
    """Why a table could not be read. `row` is the 1-based criterion row it stopped at, when it
    stopped at one. `check_problem` is set when the reason is an invalid `Check` cell."""

    code: str
    message: str
    fix_hint: str
    row: int | None = None
    check_problem: CheckProblem | None = None


@dataclass(frozen=True)
class MarkingTable:
    """`none`: the body has no marking table. `table`: read. `unreadable`: a table is there but is
    outside the exact form, `problem` says why. `points_total` is None unless the table was read."""

    kind: Literal["none", "table", "unreadable"]
    criteria: tuple[Criterion, ...] = ()
    points_total: int | None = None
    problem: TableProblem | None = None

    @property
    def present(self) -> bool:
        """True when the body has a marking table, readable or not (B2 `marking_table.present`)."""
        return self.kind != "none"


def _refused(
    code: str, template: tuple[str, str], row: int | None = None, **values: str | int
) -> MarkingTable:
    message, hint = template
    shown: dict[str, str | int] = {"row": row if row is not None else 0, **values}
    return MarkingTable(
        "unreadable",
        problem=TableProblem(code, message.format(**shown), hint.format(**shown), row),
    )


def _cells(line: str) -> list[str] | None:
    """The cells of a framed table line, or None when it does not start and end with `|`."""
    if not (line.startswith("|") and line.endswith("|")) or len(line) < 2:
        return None
    return line[1:-1].split("|")


def _read_criterion(row: int, cells: list[str]) -> Criterion | MarkingTable:
    """One criterion from its four trimmed cells, or the refusal. The Markdown and the HTML reader
    share it, so both judge a row the same way."""
    name, points, full_marks, check_cell = cells
    if name == "":
        return _refused("empty_criterion", messages.TABLE_EMPTY_CRITERION, row)
    if not _ASCII_DIGITS.fullmatch(points):
        return _refused("bad_points", messages.TABLE_BAD_POINTS, row, points=points)
    if len(points) > MAX_POINTS_DIGITS:
        return _refused(
            "bad_points",
            messages.TABLE_POINTS_TOO_LONG,
            row,
            digits=len(points),
            limit=MAX_POINTS_DIGITS,
        )
    parsed = parse_check_cell(check_cell)
    if parsed.problem is not None:
        message, hint = messages.TABLE_INVALID_CHECK
        return MarkingTable(
            "unreadable",
            problem=TableProblem(
                "invalid_check",
                message.format(row=row, detail=parsed.problem.message),
                hint.format(row=row, hint=parsed.problem.fix_hint),
                row,
                parsed.problem,
            ),
        )
    return Criterion(name, int(points), full_marks, parsed.checks)


def read_marking_table(text: str) -> MarkingTable:
    """Read the one marking table of an assignment body, in the exact form of PRD B1.3."""
    lines = _LINE_END.split(text)
    starts = [i for i, line in enumerate(lines) if line.strip(_SPACES) == START_MARKER]
    ends = [i for i, line in enumerate(lines) if line.strip(_SPACES) == END_MARKER]
    if not starts and not ends:
        return MarkingTable("none")
    if len(starts) > 1 or len(ends) > 1:
        return _refused("several_tables", messages.TABLE_SEVERAL)
    if not starts or ends and ends[0] < starts[0]:
        return _refused("end_without_start", messages.TABLE_END_WITHOUT_START)
    if not ends:
        return _refused("table_not_closed", messages.TABLE_NOT_CLOSED)

    body = [line.strip(_SPACES) for line in lines[starts[0] + 1 : ends[0]]]
    if not body:
        return _refused("no_header", messages.TABLE_NO_HEADER)
    header = _cells(body[0])
    if header is None or tuple(cell.strip(_SPACES) for cell in header) != HEADER_CELLS:
        return _refused("bad_header", messages.TABLE_BAD_HEADER)
    separator = _cells(body[1]) if len(body) > 1 else None
    if (
        separator is None
        or len(separator) != len(HEADER_CELLS)
        or not all(_SEPARATOR_CELL.fullmatch(cell.strip(_SPACES)) for cell in separator)
    ):
        return _refused("bad_separator", messages.TABLE_BAD_SEPARATOR)
    if len(body) == 2:
        return _refused("no_criteria", messages.TABLE_NO_CRITERIA)

    criteria: list[Criterion] = []
    for row, line in enumerate(body[2:], start=1):
        if "|" not in line:  # a blank line or a line of text between the rows
            return _refused("unexpected_line", messages.TABLE_UNEXPECTED_LINE, row)
        cells = _cells(line)
        if cells is None:
            return _refused("not_a_table_row", messages.TABLE_NOT_A_ROW, row)
        if len(cells) != len(HEADER_CELLS):
            return _refused(
                "wrong_cell_count", messages.TABLE_WRONG_CELLS, row, count=len(cells)
            )
        criterion = _read_criterion(row, [cell.strip(_SPACES) for cell in cells])
        if isinstance(criterion, MarkingTable):
            return criterion
        criteria.append(criterion)
    return MarkingTable("table", tuple(criteria), sum(c.points for c in criteria))

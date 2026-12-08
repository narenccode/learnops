"""The B1.3 marking table as HTML: write it, and read it back (FR-S-04, PRD B1.3).

Course Studio writes this HTML into the assignment description. Whatever reads a description from
Moodle (reverse import, the grading assistant) uses the reader here, so there is one form and one
parser (PRD EXT-09). Both directions take text and return data: no file and no network.

B1.3 fixes only that the HTML keeps `data-marking-table="v1"`. The choices made here:

* the two marker comments are written too (decision 0019: Moodle keeps them);
* cell text is plain text, so `**bold**` is shown with its asterisks;
* the `Check` column is written as `a; b`, or `—` when there is no check;
* reading keeps the text of any tag inside a cell (an editor adds `<p>`, `<strong>`, `<br>`) and
  drops a `<caption>` and the content of `<script>` and `<style>`; a line break and a no-break space at the end of a cell are layout, not text;
* a row in `<tfoot>` is refused, so that a "Total" row is never counted as a criterion;
* anything else that changes the shape of the table is refused with a reason, never repaired.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser

from . import messages
from .marking_table import (
    END_MARKER,
    HEADER_CELLS,
    NO_CHECK,
    START_MARKER,
    Criterion,
    MarkingTable,
    TableProblem,
    _read_criterion,
    _refused,
)

ATTRIBUTE = "data-marking-table"
VERSION = "v1"

_MARKER_TEXT = START_MARKER.removeprefix("<!--").removesuffix("-->").strip()
_LINE_BREAK = re.compile(r"[ \t]*[\r\n]+[ \t]*")
_CELL_ENDS = " \t\r\n\xa0"
_BREAKING_TAGS = frozenset({"br", "p", "div", "li"})
_HIDDEN_TAGS = frozenset({"script", "style"})


@dataclass(frozen=True)
class RenderedTable:
    """`html` is the table, or None with `problem` saying why it was not written."""

    html: str | None
    problem: TableProblem | None = None


def _check_text(criterion: Criterion) -> str:
    checks = [
        check.name if check.argument is None else f"{check.name}:{check.argument}"
        for check in criterion.checks
    ]
    return "; ".join(checks) or NO_CHECK


def _row(tag: str, cells: tuple[str, ...]) -> str:
    return "<tr>" + "".join(f"<{tag}>{escape(c)}</{tag}>" for c in cells) + "</tr>"


def render_marking_table_html(
    table: MarkingTable, assignment_points: int
) -> RenderedTable:
    """The HTML of a table read by `read_marking_table`, for an assignment worth
    `assignment_points`. Refused when there is no readable table or the points do not match."""
    if table.problem is not None:
        return RenderedTable(None, table.problem)
    if table.kind == "none":
        message, hint = messages.TABLE_RENDER_NO_TABLE
        return RenderedTable(None, TableProblem("no_table", message, hint))
    if table.points_total != assignment_points:
        message, hint = messages.TABLE_POINTS_MISMATCH
        values = {"total": table.points_total, "points": assignment_points}
        return RenderedTable(
            None,
            TableProblem("points_mismatch", message.format(**values), hint),
        )
    rows = [
        _row("td", (c.name, str(c.points), c.full_marks_when, _check_text(c)))
        for c in table.criteria
    ]
    lines = [
        START_MARKER,
        f'<table {ATTRIBUTE}="{VERSION}">',
        "<thead>",
        _row("th", HEADER_CELLS),
        "</thead>",
        "<tbody>",
        *rows,
        "</tbody>",
        "</table>",
        END_MARKER,
    ]
    return RenderedTable("\n".join(lines))


@dataclass
class _Cell:
    text: str = ""
    merged: bool = False


class _TableCollector(HTMLParser):
    """Collects the rows of the marked table. The first problem of shape is kept in `problem`."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found = 0
        self.marker_seen = False
        self.problem: tuple[str, tuple[str, str]] | None = None
        self.rows: list[list[_Cell]] = []
        self._inside = False
        self._caption = False
        self._hidden = False
        self._footer = False
        self._cell: _Cell | None = None

    @property
    def unclosed(self) -> bool:
        return self._inside

    def _fail(self, code: str, template: tuple[str, str]) -> None:
        if self.problem is None:
            self.problem = (code, template)

    def handle_comment(self, data: str) -> None:
        if data.strip() == _MARKER_TEXT:
            self.marker_seen = True

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if self._inside:
            self._inside_tag(tag, values)
        elif tag == "table" and ATTRIBUTE in values:
            self.found += 1
            if values[ATTRIBUTE] != VERSION:
                self._fail("unknown_version", messages.HTML_UNKNOWN_VERSION)
            self._inside = True

    def _inside_tag(self, tag: str, values: dict[str, str | None]) -> None:
        if tag == "table":
            self._fail("nested_table", messages.HTML_NESTED_TABLE)
        elif tag == "caption":
            self._caption = True
        elif tag in _HIDDEN_TAGS:
            self._hidden = True
        elif tag == "tfoot":
            self._footer = True
            self._cell = None
        elif self._footer and tag in ("tr", "td", "th"):
            self._fail("footer_row", messages.HTML_FOOTER_ROW)
        elif tag == "tr":
            self.rows.append([])
            self._cell = None
        elif tag in ("td", "th"):
            if not self.rows:
                self.rows.append([])
            merged = any(
                values.get(name) not in (None, "1") for name in ("colspan", "rowspan")
            )
            self._cell = _Cell(merged=merged)
            self.rows[-1].append(self._cell)
        elif tag in _BREAKING_TAGS and self._cell is not None:
            self._cell.text += "\n"

    def handle_endtag(self, tag: str) -> None:
        if not self._inside:
            return
        if tag == "table":
            self._inside = False
            self._cell = None
        elif tag == "caption":
            self._caption = False
        elif tag in _HIDDEN_TAGS:
            self._hidden = False
        elif tag == "tfoot":
            self._footer = False
        elif tag in ("td", "th", "tr"):
            self._cell = None
        elif tag in _BREAKING_TAGS and self._cell is not None:
            self._cell.text += "\n"

    def handle_data(self, data: str) -> None:
        if not self._inside or self._caption or self._hidden:
            return
        if self._cell is not None:
            self._cell.text += data
        elif data.strip():
            self._fail("unexpected_text", messages.HTML_UNEXPECTED_TEXT)


def _cell_text(cell: _Cell) -> str:
    return _LINE_BREAK.sub(" ", cell.text.strip(_CELL_ENDS))


def read_marking_table_html(html: str) -> MarkingTable:
    """Read the marking table of an assignment description. The result is the same type as
    `read_marking_table` gives for Markdown."""
    collector = _TableCollector()
    try:
        collector.feed(html)
        collector.close()
    except (AssertionError, ValueError):  # html.parser raises these on broken markup
        return _refused("bad_html", messages.HTML_UNREADABLE)

    if collector.found == 0:
        if collector.marker_seen:
            return _refused("attribute_missing", messages.HTML_ATTRIBUTE_MISSING)
        return MarkingTable("none")
    if collector.found > 1:
        return _refused("several_tables", messages.HTML_SEVERAL)
    if collector.problem is not None:
        return _refused(*collector.problem)
    if collector.unclosed:
        return _refused("table_not_closed", messages.HTML_NOT_CLOSED)
    return _read_rows(collector.rows)


def _read_rows(rows: list[list[_Cell]]) -> MarkingTable:
    if not rows:
        return _refused("no_header", messages.HTML_BAD_HEADER)
    if tuple(_cell_text(cell) for cell in rows[0]) != HEADER_CELLS:
        return _refused("bad_header", messages.HTML_BAD_HEADER)
    if len(rows) == 1:
        return _refused("no_criteria", messages.TABLE_NO_CRITERIA)
    criteria: list[Criterion] = []
    for number, cells in enumerate(rows[1:], start=1):
        if any(cell.merged for cell in cells):
            return _refused("merged_cells", messages.HTML_MERGED_CELLS, number)
        if len(cells) != len(HEADER_CELLS):
            return _refused(
                "wrong_cell_count",
                messages.HTML_WRONG_CELLS,
                number,
                count=len(cells),
            )
        criterion = _read_criterion(number, [_cell_text(cell) for cell in cells])
        if isinstance(criterion, MarkingTable):
            return criterion
        criteria.append(criterion)
    return MarkingTable("table", tuple(criteria), sum(c.points for c in criteria))

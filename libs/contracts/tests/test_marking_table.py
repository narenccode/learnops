"""The strict B1.3 marking-table reader (PRD B1.3, EXT-09): real task bodies, the PRD example, refusals.

The reader reads only the exact form B1.3 shows. Anything B1.3 does not define is refused with a
reason, never repaired (`docs/design/grading.md` §4.3b). Every choice that B1.3 leaves open is pinned
by a test here and listed as an open point in `docs/traceability.md`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from contracts import marking_table as mt

from .helpers import ROOT

B82 = ROOT / "testdata" / "b8-2-sample-course" / "package"
CK09 = ROOT / "testdata" / "b8-3-planted-errors" / "ck-09-marking-table-sum" / "package"
PRD = (ROOT / "docs" / "PRD.md").read_text(encoding="utf-8")

START = "<!-- marking-table v1 -->"
END = "<!-- /marking-table -->"
HEADER = "| Criterion | Points | Full marks when | Check |"
SEPARATOR = "|---|---|---|---|"


def _table(*rows: str, header: str = HEADER, separator: str = SEPARATOR) -> str:
    return "\n".join([START, header, separator, *rows, END])


def _read(path: Path) -> mt.MarkingTable:
    return mt.read_marking_table(path.read_text(encoding="utf-8"))


def _assignments(package: Path) -> dict[str, int]:
    """body file -> points, read from the package's own course.yaml."""
    course = yaml.safe_load((package / "course.yaml").read_text(encoding="utf-8"))
    return {
        activity["body"]: activity["points"]
        for section in course["sections"]
        for activity in section["activities"]
        if activity["type"] == "assignment"
    }


# --- real data: the four B8.2 tasks, the planted CK-09 variant, and the PRD's own example ---


def test_every_b8_2_task_reads_and_its_points_add_up_to_the_assignment_points() -> None:
    assignments = _assignments(B82)
    assert len(assignments) == 4
    for body, points in assignments.items():
        table = _read(B82 / body)
        assert table.kind == "table", body
        assert table.problem is None
        assert table.points_total == points == 25, body
        assert sum(c.points for c in table.criteria) == table.points_total


def test_every_check_in_the_b8_2_tables_is_a_known_check() -> None:
    names = {
        check.name
        for body in _assignments(B82)
        for criterion in _read(B82 / body).criteria
        for check in criterion.checks
    }
    assert names <= set(mt.KNOWN_CHECKS)
    assert {"repo_clone", "http_ok", "readme_sections", "word_count"} <= names


def test_week_2_has_the_four_criteria_the_task_shows() -> None:
    table = _read(B82 / "weeks" / "02-task.md")
    assert [(c.name, c.points) for c in table.criteria] == [
        ("Repository", 5),
        ("Document answers", 10),
        ("README", 5),
        ("Weak answers", 5),
    ]
    readme = table.criteria[2]
    assert [(k.name, k.argument) for k in readme.checks] == [
        ("readme_sections", "Setup,Usage")
    ]
    assert table.criteria[3].checks == ()  # "—": mentor judgement only
    assert table.criteria[0].full_marks_when == "The repository link clones"


def test_the_planted_ck_09_variant_reads_as_20_points_for_a_25_point_task() -> None:
    body = "weeks/02-task.md"
    table = _read(CK09 / body)
    assert table.kind == "table" and table.points_total == 20
    assert (
        _assignments(CK09)[body] == 25
    )  # CK-09: the table does not add up to the assignment


def test_the_example_table_printed_in_prd_b1_3_reads_as_printed() -> None:
    block = PRD.split("### B1.3", 1)[1].split("```markdown", 1)[1].split("```", 1)[0]
    table = mt.read_marking_table(block)
    assert table.kind == "table" and table.points_total == 10
    assert [c.name for c in table.criteria] == [
        "Working demo",
        "Code quality",
        "Reflection",
    ]
    code_quality = table.criteria[1]
    assert [(k.name, k.argument) for k in code_quality.checks] == [
        ("repo_file", "README.md"),
        ("command", "setup"),
    ]


def test_a_body_with_text_around_the_table_reads_the_same() -> None:
    body = f"# Task\n\nSome words.\n\n{_table('| A | 4 | x | repo_clone |')}\n\nMore words.\n"
    assert mt.read_marking_table(body).points_total == 4


# --- no table at all ---


@pytest.mark.parametrize(
    "text", ["", "# A task\n\nNo table here.\n", "| A | 1 | x | — |\n"]
)
def test_a_body_without_the_markers_has_no_table(text: str) -> None:
    table = mt.read_marking_table(text)
    assert table.kind == "none" and not table.present
    assert table.points_total is None and table.criteria == () and table.problem is None


# --- strict refusals: each says why, none is repaired ---


@pytest.mark.parametrize(
    "text, code",
    [
        (f"{START}\n{HEADER}\n{SEPARATOR}\n| A | 1 | x | — |\n", "table_not_closed"),
        (f"{HEADER}\n{SEPARATOR}\n| A | 1 | x | — |\n{END}\n", "end_without_start"),
        (
            f"{END}\n{START}\n{HEADER}\n{SEPARATOR}\n| A | 1 | x | — |\n",
            "end_without_start",
        ),
        (
            _table("| A | 1 | x | — |") + "\n" + _table("| B | 2 | y | — |"),
            "several_tables",
        ),
        (
            f"{START}\n{START}\n{HEADER}\n{SEPARATOR}\n| A | 1 | x | — |\n{END}\n",
            "several_tables",
        ),
        (
            _table(
                "| A | 1 | x | — |",
                header="| Name | Points | Full marks when | Check |",
            ),
            "bad_header",
        ),
        (
            _table(
                "| A | 1 | x | — |",
                header="| criterion | Points | Full marks when | Check |",
            ),
            "bad_header",
        ),
        (
            _table(
                "| A | 1 | x | — |", header="| Criterion | Points | Full marks when |"
            ),
            "bad_header",
        ),
        (_table("| A | 1 | x | — |", separator="|:---|---|---|---|"), "bad_separator"),
        (_table("| A | 1 | x | — |", separator="|--|--|--|--|"), "bad_separator"),
        (_table("| A | 1 | x | — |", separator="|---|---|---|"), "bad_separator"),
        (_table("| A | 1 | x |"), "wrong_cell_count"),
        (_table("| A | 1 | x | y | z |"), "wrong_cell_count"),
        (_table(r"| A \| B | 1 | x | — |"), "wrong_cell_count"),
        (_table("A | 1 | x | — |"), "not_a_table_row"),
        (_table("| A | 1 | x | —"), "not_a_table_row"),
        (_table("| A | 1 | x | — |", "", "| B | 1 | x | — |"), "unexpected_line"),
        (_table("| A | 1 | x | — |", "A note between rows."), "unexpected_line"),
        (f"{START}\n{HEADER}\n{SEPARATOR}\n{END}\n", "no_criteria"),
        (f"{START}\n{END}\n", "no_header"),
        (_table("|  | 1 | x | — |"), "empty_criterion"),
        (_table("| A |  | x | — |"), "bad_points"),
        (_table("| A | 4.5 | x | — |"), "bad_points"),
        (_table("| A | -1 | x | — |"), "bad_points"),
        (_table("| A | +1 | x | — |"), "bad_points"),
        (_table("| A | ٣ | x | — |"), "bad_points"),
        (_table("| A | 1 0 | x | — |"), "bad_points"),
    ],
)
def test_a_table_outside_the_exact_form_is_refused_with_a_reason(
    text: str, code: str
) -> None:
    table = mt.read_marking_table(text)
    assert table.kind == "unreadable", text
    assert table.present
    assert table.points_total is None and table.criteria == ()
    assert table.problem is not None and table.problem.code == code
    assert table.problem.message.strip() and table.problem.fix_hint.strip()
    assert "{" not in table.problem.message and "{" not in table.problem.fix_hint


def test_a_refusal_names_the_row_it_stopped_at() -> None:
    table = mt.read_marking_table(
        _table("| A | 1 | x | — |", "| B | 2 | y | — |", "| C | many | z | — |")
    )
    assert table.problem is not None and table.problem.code == "bad_points"
    assert table.problem.row == 3  # the third criterion row
    assert "3" in table.problem.message


def test_a_bad_check_cell_makes_the_table_unreadable_and_keeps_the_cell_problem() -> (
    None
):
    table = mt.read_marking_table(
        _table("| A | 1 | x | repo_clone |", "| B | 2 | y | word_count:0 |")
    )
    assert table.kind == "unreadable" and table.points_total is None
    assert table.problem is not None and table.problem.code == "invalid_check"
    assert table.problem.row == 2
    assert table.problem.check_problem is not None
    assert table.problem.check_problem.rule == "CK-09"
    assert table.problem.check_problem.check == "word_count"


def test_a_marker_inside_a_fenced_example_is_counted_so_two_tables_are_refused() -> (
    None
):
    """B1.3 says nothing about fences. The reader does not guess: a second marker pair is refused."""
    text = (
        _table("| A | 1 | x | — |")
        + "\n\n```markdown\n"
        + _table("| B | 1 | x | — |")
        + "\n```\n"
    )
    assert mt.read_marking_table(text).problem is not None
    assert mt.read_marking_table(text).problem.code == "several_tables"  # type: ignore[union-attr]


# --- what is allowed ---


def test_spaces_and_tabs_around_cells_and_markers_are_ignored_but_nothing_else_changes() -> (
    None
):
    text = (
        f"  {START}\t\n"
        f"\t| Criterion |  Points | Full marks when | Check |  \n"
        f"|---|---|---|---|\n"
        f"|  Spaced name  |  7  |  Some  words  |  repo_clone  |\n"
        f"{END}  \n"
    )
    table = mt.read_marking_table(text)
    assert table.kind == "table"
    criterion = table.criteria[0]
    assert (criterion.name, criterion.points, criterion.full_marks_when) == (
        "Spaced name",
        7,
        "Some  words",
    )


def test_zero_points_and_an_empty_full_marks_text_are_allowed() -> None:
    table = mt.read_marking_table(_table("| Extra | 0 |  | — |"))
    assert table.kind == "table" and table.points_total == 0
    assert table.criteria[0].full_marks_when == ""


def test_lf_crlf_and_cr_line_ends_give_the_same_table() -> None:
    body = _table("| A | 4 | x | repo_clone |", "| B | 6 | y | — |")
    lf = mt.read_marking_table(body)
    assert lf.kind == "table" and lf.points_total == 10
    assert mt.read_marking_table(body.replace("\n", "\r\n")) == lf
    assert mt.read_marking_table(body.replace("\n", "\r")) == lf


def test_the_reader_does_not_split_on_other_unicode_line_separators() -> None:
    """str.splitlines() would also split on U+2028 and U+0085; B1.3 names LF, CRLF and CR only."""
    body = _table("| A B | 4 | x | — |")
    table = mt.read_marking_table(body)
    assert table.kind == "table" and table.criteria[0].name == "A B"


def test_duplicate_criterion_names_are_not_judged_here() -> None:
    """Slugs and uniqueness are Module 3's addition (design 4.3b); the reader only reads."""
    table = mt.read_marking_table(_table("| A | 1 | x | — |", "| A | 2 | y | — |"))
    assert table.kind == "table" and table.points_total == 3


def test_the_result_objects_are_immutable() -> None:
    table = mt.read_marking_table(_table("| A | 1 | x | — |"))
    with pytest.raises(AttributeError):
        table.points_total = 99  # type: ignore[misc]
    with pytest.raises(AttributeError):
        table.criteria[0].points = 99  # type: ignore[misc]


def test_the_reader_is_pure_text_in_and_data_out() -> None:
    """No file, network or clock: the module imports only the standard library and its own messages."""
    source = (ROOT / "libs" / "contracts" / "marking_table.py").read_text(
        encoding="utf-8"
    )
    imports = set(re.findall(r"^(?:from|import)\s+([\w.]+)", source, flags=re.M))
    assert imports <= {"__future__", "re", "dataclasses", "typing", "messages", "."} | {
        "collections.abc"
    }, imports


# --- review (Harshitha, #271): a huge Points value must be refused, never crash ----------------


def test_a_very_long_points_value_is_refused_not_a_crash() -> None:
    """int() of more than 4300 digits raises ValueError in Python; the reader must refuse instead."""
    table = mt.read_marking_table(_table("| A | " + "9" * 5000 + " | x | \u2014 |"))
    assert table.kind == "unreadable" and table.points_total is None
    assert table.problem is not None and table.problem.code == "bad_points"
    assert table.problem.row == 1
    assert "5000" in table.problem.message and "{" not in table.problem.fix_hint


@pytest.mark.parametrize("digits", [10, 11, 4300, 4301, 100000])
def test_points_longer_than_the_limit_are_refused(digits: int) -> None:
    table = mt.read_marking_table(_table("| A | " + "1" * digits + " | x | \u2014 |"))
    assert table.kind == "unreadable"
    assert table.problem is not None and table.problem.code == "bad_points"


def test_the_longest_allowed_points_value_is_read() -> None:
    assert mt.MAX_POINTS_DIGITS == 9
    table = mt.read_marking_table(
        _table("| A | 999999999 | x | \u2014 |", "| B | 1 | y | \u2014 |")
    )
    assert table.kind == "table" and table.points_total == 1_000_000_000


def test_leading_zeros_count_as_digits_for_the_limit() -> None:
    """A value is judged by what is written: 0000000001 is ten digits, so it is refused."""
    table = mt.read_marking_table(_table("| A | 0000000001 | x | \u2014 |"))
    assert table.kind == "unreadable" and table.problem is not None
    assert table.problem.code == "bad_points"


_TOKENS = [
    "|", "-", ";", ":", ",", " ", "\t", "\n", "\r", "\r\n", "\u2014", "\u00a0", "\u2028", "0", "9", "a", "z",
    "\u0663", "word_count", "http_ok", "readme_sections", "repo_clone", "repo_file", "command", "demo_url",
    START, END, HEADER, SEPARATOR, "| A | 1 | x | \u2014 |", "| B | 22 | y | word_count:5 |",
    "9" * 50, "9" * 5000, "<!--", "-->", "`", "\\|",
]  # fmt: skip


def test_random_text_never_raises() -> None:
    """Whatever text comes in, both functions return a result: a crash would break a whole run."""
    import random

    rng = random.Random(20261129)
    for _ in range(4000):
        text = "".join(rng.choice(_TOKENS) for _ in range(rng.randint(0, 14)))
        cell = mt.parse_check_cell(text)
        assert cell.kind in ("checks", "none", "invalid")
        assert (cell.kind == "invalid") == (cell.problem is not None)
        table = mt.read_marking_table(text)
        assert table.kind in ("none", "table", "unreadable")
        if table.kind == "table":
            assert isinstance(table.points_total, int) and table.criteria
        else:
            assert table.points_total is None and table.criteria == ()
        assert (table.kind == "unreadable") == (table.problem is not None)
        if table.problem is not None:
            assert table.problem.message.strip() and table.problem.fix_hint.strip()
            assert (
                "{" not in table.problem.message and "{" not in table.problem.fix_hint
            )

"""The B1.3 `Check` cell parser (PRD B1.3, EXT-09), tested against the shared vectors.

The 23 cases in `contracts/test-vectors/check-cells.v1.json` are the contract: this parser must give
exactly their results. The tests after them are the points B1.3 does not state; each one pins the
choice this parser makes and is listed as an open point in `docs/traceability.md`, so a later
decision can change it in one place.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from contracts import marking_table as mt

from .helpers import ROOT

VECTORS = ROOT / "contracts" / "test-vectors" / "check-cells.v1.json"
CASES: list[dict[str, Any]] = json.loads(VECTORS.read_text(encoding="utf-8"))["cases"]
PRD = (ROOT / "docs" / "PRD.md").read_text(encoding="utf-8")


def test_the_vectors_file_has_the_agreed_twenty_three_cases() -> None:
    assert len(CASES) == 23
    assert len({case["id"] for case in CASES}) == 23


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_the_parser_gives_the_result_of_every_shared_vector(
    case: dict[str, Any],
) -> None:
    result = mt.parse_check_cell(case["cell"])
    expected = case["expected"]
    assert result.kind == expected["result"]
    if expected["result"] == "checks":
        assert [
            {"name": check.name, "argument": check.argument} for check in result.checks
        ] == expected["checks"]
        assert result.problem is None
    elif expected["result"] == "none":
        assert result.checks == () and result.problem is None
    else:
        assert result.checks == ()
        assert result.problem is not None
        assert result.problem.rule == expected["rule"] == "CK-09"
        assert result.problem.check == expected["check"]


def test_the_known_names_are_the_six_names_of_the_prd() -> None:
    section = PRD.split("**Machine checks", 1)[1].split("**Sandbox", 1)[0]
    names = re.findall(r"`([a-z_]+)(?::[^`]*)?`", section)
    assert set(names) == set(mt.KNOWN_CHECKS)
    assert len(mt.KNOWN_CHECKS) == 6


# --- points B1.3 does not state: the choice this parser makes (open points in traceability) ---


def test_the_first_failing_check_in_cell_order_is_the_one_reported() -> None:
    """Said by Student 2 in the #110 review: `word_count:0;repo_clon` reports word_count."""
    problem = mt.parse_check_cell("word_count:0;repo_clon").problem
    assert problem is not None and problem.check == "word_count"
    problem = mt.parse_check_cell("repo_clon;word_count:0").problem
    assert problem is not None and problem.check == "repo_clon"


def test_the_em_dash_mixed_with_other_checks_is_an_unknown_name() -> None:
    result = mt.parse_check_cell("—;word_count:5")
    assert result.kind == "invalid"
    assert result.problem is not None and result.problem.check == "—"


@pytest.mark.parametrize("cell", ["   ", "\t", " \t "])
def test_a_cell_of_only_spaces_or_tabs_is_blank(cell: str) -> None:
    assert mt.parse_check_cell(cell).kind == "none"


def test_a_no_break_space_is_not_a_space() -> None:
    """B1.3 says spaces; U+00A0 is not one, so a cell of only that is a check with an unknown name."""
    result = mt.parse_check_cell(" ")
    assert result.kind == "invalid" and result.problem is not None
    assert result.problem.check == " "


def test_a_space_before_the_colon_makes_the_name_unknown() -> None:
    result = mt.parse_check_cell("word_count :200")
    assert result.kind == "invalid" and result.problem is not None
    assert result.problem.check == "word_count "


@pytest.mark.parametrize(
    "cell, name, argument",
    [
        ("repo_file:README.md", "repo_file", "README.md"),
        ("repo_file:../secret", "repo_file", "../secret"),
        ("command:setup", "command", "setup"),
        ("repo_file", "repo_file", None),
        ("command", "command", None),
        ("repo_clone", "repo_clone", None),
        ("repo_clone:anything", "repo_clone", "anything"),
        ("repo_clone:", "repo_clone", ""),
    ],
)
def test_arguments_b1_3_does_not_define_are_not_validated(
    cell: str, name: str, argument: str | None
) -> None:
    """`repo_file:<path>`, `command:<name>` and an argument for `repo_clone` are not defined in v1:
    the parser passes them on and decides nothing (Module 3 adds its own path guard)."""
    result = mt.parse_check_cell(cell)
    assert result.kind == "checks"
    assert [(c.name, c.argument) for c in result.checks] == [(name, argument)]


@pytest.mark.parametrize("cell", ["word_count", "http_ok", "readme_sections"])
def test_a_check_that_needs_an_argument_fails_without_one(cell: str) -> None:
    result = mt.parse_check_cell(cell)
    assert result.kind == "invalid" and result.problem is not None
    assert result.problem.check == cell


@pytest.mark.parametrize(
    "cell", ["word_count:1", "word_count:007", "word_count:99999999999"]
)
def test_word_count_accepts_ascii_digits_with_a_value_of_at_least_one(
    cell: str,
) -> None:
    assert mt.parse_check_cell(cell).kind == "checks"


@pytest.mark.parametrize(
    "cell", ["word_count:00", "word_count:-3", "word_count:5.5", "word_count:١"]
)
def test_word_count_refuses_zero_sign_decimal_and_other_scripts(cell: str) -> None:
    assert mt.parse_check_cell(cell).kind == "invalid"


def test_a_tab_is_ignored_like_a_space_around_a_check_and_its_argument() -> None:
    result = mt.parse_check_cell("\thttp_ok:\tdemo_url\t;\tword_count: 5 ")
    assert [(c.name, c.argument) for c in result.checks] == [
        ("http_ok", "demo_url"),
        ("word_count", "5"),
    ]


def test_the_argument_keeps_its_inner_spaces_and_a_second_colon() -> None:
    result = mt.parse_check_cell("readme_sections: Setup , Usage ")
    assert result.checks[0].argument == "Setup , Usage"
    other = mt.parse_check_cell("command:a:b")
    assert other.checks[0].argument == "a:b"


def test_every_problem_says_what_happened_and_what_to_do() -> None:
    cells = [
        "",  # not a problem
        ";x",
        "nope",
        "word_count:0",
        "http_ok:other",
        "readme_sections:",
        "readme_sections:a,,b",
        "word_count",
    ]
    for cell in cells[1:]:
        problem = mt.parse_check_cell(cell).problem
        assert problem is not None, cell
        assert problem.message.strip() and problem.fix_hint.strip()
        assert (
            "{" not in problem.message and "{" not in problem.fix_hint
        )  # fully filled in
        assert problem.code


def test_the_parser_never_returns_checks_and_a_problem_together() -> None:
    for case in CASES:
        result = mt.parse_check_cell(case["cell"])
        assert (result.kind == "checks") == bool(result.checks)
        assert (result.kind == "invalid") == (result.problem is not None)


@pytest.mark.parametrize(
    "cell", [";repo_clone", "repo_clone;", "repo_clone;;word_count:5", ";", " ; "]
)
def test_an_empty_check_is_reported_as_empty_not_as_an_unknown_name(cell: str) -> None:
    """The vectors only see check == ""; the user must also be told what is wrong: a stray ';'."""
    problem = mt.parse_check_cell(cell).problem
    assert problem is not None
    assert problem.code == "check_empty" and problem.check == ""
    assert "';'" in problem.message
    assert "unknown" not in problem.message and "not a check" not in problem.message

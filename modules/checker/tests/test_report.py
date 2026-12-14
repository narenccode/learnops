"""The report built from rule results (FR-C-04; checker design §3.6)."""

import datetime
import json
from pathlib import Path
from typing import Any

import pytest

from checker import __version__
from checker.report import Report, build_report, to_json, to_text
from checker.rules import Result, State, parse_model, run_rules
from checker.rules.result import Item

EXAMPLES = Path(__file__).resolve().parents[3] / "contracts/examples/course-model.v1"
TASK = Item(section=2, idnumber="wk-02-task", title="Week 2 task")


def finding(**over: Any) -> Result:
    values: dict[str, Any] = {
        "rule": "CK-09",
        "state": State.FINDING,
        "item": TASK,
        "message": "The table and the points differ.",
        "fix_hint": "Make them equal.",
    }
    return Result(**{**values, **over})


def skipped(code: str = "null_value", **over: Any) -> Result:
    values: dict[str, Any] = {
        "rule": "CK-08",
        "state": State.NOT_CHECKED,
        "item": None,
        "message": "There is no completion data.",
        "reason_code": code,
    }
    return Result(**{**values, **over})


def report(*results: Result) -> Report:
    return build_report(
        results,
        kind="package",
        name="sample-course",
        run_date=datetime.date(2026, 12, 8),
    )


def test_json_has_the_fields_of_the_design() -> None:
    passed = Result("CK-06", State.PASS, TASK)
    assert to_json(report(passed, finding(), skipped())) == {
        "checker_version": __version__,
        "input": {"kind": "package", "name": "sample-course", "run_date": "2026-12-08"},
        "summary": {"errors": 1, "warnings": 0, "not_checked": 1},
        "findings": [
            {
                "rule": "CK-09",
                "severity": "error",
                "message": "The table and the points differ.",
                "fix_hint": "Make them equal.",
                "item": {
                    "section": 2,
                    "idnumber": "wk-02-task",
                    "title": "Week 2 task",
                },
            }
        ],
        "unreachable_explained": [],
        "not_checked": [
            {
                "rule": "CK-08",
                "item": {"section": None, "idnumber": None, "title": None},
                "reason_code": "null_value",
                "reason": "There is no completion data.",
            }
        ],
    }


@pytest.mark.parametrize(
    ("results", "code"),
    [
        ((), 0),
        ((skipped(),), 0),
        ((finding(severity="warning"),), 0),
        ((finding(),), 1),
        ((skipped(), finding()), 1),
    ],
)
def test_only_an_error_finding_gives_exit_1(
    results: tuple[Result, ...], code: int
) -> None:
    assert report(*results).exit_code == code


def test_text_shows_what_where_and_how_to_fix() -> None:
    text = to_text(report(finding(), skipped()))
    assert "sample-course" in text and "2026-12-08" in text
    assert "Errors (1)" in text and "Not checked (1)" in text
    assert "CK-09  The table and the points differ." in text
    assert "Where: section 2, wk-02-task, Week 2 task" in text
    assert "Fix: Make them equal." in text
    assert "CK-08  There is no completion data." in text
    assert "Warnings" not in text


def test_warnings_have_their_own_group() -> None:
    text = to_text(report(finding(severity="warning"), finding()))
    assert text.index("Errors (1)") < text.index("Warnings (1)")
    assert text.splitlines()[-1] == "1 error, 1 warning, 0 not checked"


def test_the_summary_line_counts_each_reason() -> None:
    results = (skipped("null_value"), skipped("hidden_item"), skipped("null_value"))
    assert to_text(report(*results)).splitlines()[-1] == (
        "0 errors, 3 not checked: 1 hidden_item, 2 null_value"
    )


def test_a_result_is_never_called_clean() -> None:
    text = to_text(report(Result("CK-06", State.PASS, TASK)))
    assert text.splitlines()[-1] == "0 errors, 0 not checked"
    assert "clean" not in text.lower() and "passed" not in text.lower()


def test_course_text_cannot_control_the_terminal() -> None:
    item = Item(section=1, idnumber="a\x1b[2J", title="line\nbreak ‮evil")
    text = to_text(report(finding(item=item, message="bad\rmessage\x07")))
    assert not any(c in text for c in "\x1b\r\x07‮")
    assert "line\\nbreak" in text


def test_text_of_other_scripts_is_kept() -> None:
    title = "ಕನ್ನಡ क्‍ष a b"
    text = to_text(report(finding(item=Item(1, None, title))))
    assert f"Where: section 1, {title}" in text


@pytest.mark.parametrize("bad", [{"severity": "fatal"}, {"state": "something new"}])
def test_a_result_the_report_cannot_place_is_refused(bad: dict[str, Any]) -> None:
    # Dropping it would let a problem disappear from the report.
    with pytest.raises(ValueError):
        report(finding(**bad))


@pytest.mark.parametrize("code", [None, ""])
def test_not_checked_without_a_reason_code_is_refused(code: str | None) -> None:
    # Design 3.6: every `not checked` entry carries a reason code, and the summary counts by it.
    with pytest.raises(ValueError):
        report(Result("CK-10", State.NOT_CHECKED, TASK, reason_code=code))


@pytest.mark.parametrize("name", ["from-mbz", "from-package"])
def test_the_counts_match_the_lists_on_the_contract_examples(name: str) -> None:
    path = EXAMPLES / f"{name}.json"
    results = run_rules(parse_model(path.read_text(encoding="utf-8")))
    data = to_json(report(*results))
    summary = data["summary"]
    assert summary["errors"] + summary["warnings"] == len(data["findings"])
    assert summary["not_checked"] == len(data["not_checked"])
    assert summary["not_checked"] == sum(r.state is State.NOT_CHECKED for r in results)
    json.dumps(data)  # plain data only: no Decimal, enum or dataclass

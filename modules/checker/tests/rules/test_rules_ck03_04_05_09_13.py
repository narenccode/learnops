"""CK-03, CK-04, CK-05, CK-09 and CK-13 on B2 course models (FR-C-03; checker design §3.2, §3.4).

Models are the B2 contract examples with one change each, shaped like the B8.3 variants. This does
not show that the planted errors are found: that needs the .mbz model builder (FR-C-01).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from checker.rules import Result, State, parse_model, run_rules

EXAMPLES = (
    Path(__file__).resolve().parents[4] / "contracts" / "examples" / "course-model.v1"
)
Doc = dict[str, Any]


@pytest.fixture
def mbz() -> Doc:
    loaded: Doc = parse_model((EXAMPLES / "from-mbz.json").read_text(encoding="utf-8"))
    return loaded


def activity(model: Doc, cmid: int) -> Doc:
    for section in model["sections"]:
        for found in section["activities"]:
            if found["cmid"] == cmid:
                result: Doc = found
                return result
    raise AssertionError(cmid)


def after(*cms: int, op: str = "&", e: int = 1) -> Doc:
    return {"op": op, "c": [{"type": "completion", "cm": cm, "e": e} for cm in cms]}


def of(model: Doc, rule: str, state: State = State.FINDING) -> list[Result]:
    return [r for r in run_rules(model) if r.rule == rule and r.state is state]


def sections_of(results: list[Result]) -> list[int]:
    return [r.item.section for r in results if r.item is not None]


def test_ck03_a_backup_without_a_target_is_not_checked(mbz: Doc) -> None:
    (result,) = of(mbz, "CK-03", State.NOT_CHECKED)
    assert result.item is None and result.reason_code == "null_value"


def test_ck03_compares_the_graded_sum_with_the_target(mbz: Doc) -> None:
    mbz["course"]["total_points"] = 100
    assert len(of(mbz, "CK-03", State.PASS)) == 1
    mbz["course"]["total_points"] = 120
    (finding,) = of(mbz, "CK-03")
    assert finding.message is not None and "100 points" in finding.message
    assert "difference 20" in finding.message
    assert finding.fix_hint is not None and "wk-01-task" in finding.fix_hint


def test_ck03_a_package_without_a_target_uses_100() -> None:
    model = parse_model((EXAMPLES / "from-package.json").read_text(encoding="utf-8"))
    model["course"].pop("total_points", None)
    task = next(
        a for s in model["sections"] for a in s["activities"] if a["grade_item"]
    )
    task["grade_item"]["max_grade"] += 1000
    (finding,) = of(model, "CK-03")
    assert finding.message is not None and "target is 100 " in finding.message


@pytest.mark.parametrize(
    "written,state", [("40.00000", State.PASS), ("40.00001", State.FINDING)]
)
def test_ck03_and_ck09_compare_exact_decimals(
    mbz: Doc, written: str, state: State
) -> None:
    mbz["course"]["total_points"] = 100
    activity(mbz, 103)["grade_item"]["max_grade"] = Decimal(written)
    assert len(of(mbz, "CK-03", state)) == 1
    assert [r.item.idnumber for r in of(mbz, "CK-09", state) if r.item][:1] == [
        "wk-01-task"
    ]


def test_ck03_and_ck09_never_compare_a_float(mbz: Doc) -> None:
    mbz = json.loads(json.dumps(mbz, default=float))
    mbz["course"]["total_points"] = 100.0
    activity(mbz, 103)["grade_item"]["max_grade"] = 40.0
    assert len(of(mbz, "CK-03", State.NOT_CHECKED)) == 1
    assert [r.reason_code for r in of(mbz, "CK-09", State.NOT_CHECKED)] == [
        "null_value",
        "protected_item",
    ]


def test_ck04_a_condition_on_a_missing_activity(mbz: Doc) -> None:
    mbz["sections"][3]["availability"] = after(105, 999)
    (finding,) = of(mbz, "CK-04")
    assert finding.item is not None and finding.item.section == 3
    assert sections_of(of(mbz, "CK-04", State.PASS)) == [2]


def test_ck04_previous_activity_that_resolves_to_nothing(mbz: Doc) -> None:
    activity(mbz, 101)["availability"] = after(-1)
    assert [r.item.idnumber for r in of(mbz, "CK-04") if r.item] == ["wk-01-guide"]
    activity(mbz, 101)["availability"] = None
    activity(mbz, 103)["availability"] = after(-1)  # skips the untracked practice
    assert of(mbz, "CK-04") == [] and of(mbz, "CK-13") == []


def test_ck05_two_sections_that_wait_for_each_other(mbz: Doc) -> None:
    mbz["sections"][2]["availability"] = after(
        106
    )  # in section 3, which waits for section 2
    (finding,) = of(mbz, "CK-05")
    assert finding.message is not None
    assert "section 2" in finding.message and "section 3" in finding.message
    assert of(mbz, "CK-05", State.PASS) == []


@pytest.mark.parametrize("target", [103, 101], ids=["itself", "through its section"])
def test_ck05_an_item_that_waits_for_itself(mbz: Doc, target: int) -> None:
    if target == 103:
        activity(mbz, 103)["availability"] = after(103)
    else:
        mbz["sections"][1]["availability"] = after(101)
    (finding,) = of(mbz, "CK-05")
    assert (
        finding.message is not None
        and "can only be completed after it opens" in finding.message
    )


@pytest.mark.parametrize("op", ["|", "!&"])
def test_ck05_a_circle_with_a_way_out_is_not_proven(mbz: Doc, op: str) -> None:
    activity(mbz, 101)["availability"] = after(103, op=op)
    activity(mbz, 103)["availability"] = after(101)
    assert of(mbz, "CK-05") == []
    results = of(mbz, "CK-05", State.NOT_CHECKED)
    assert [r.item.idnumber for r in results if r.item is not None] == [
        activity(mbz, 101)["idnumber"],
        activity(mbz, 103)["idnumber"],
    ]
    assert {r.reason_code for r in results} == {"unsupported_condition"}


def test_ck05_waiting_for_not_complete_is_no_circle(mbz: Doc) -> None:
    activity(mbz, 101)["availability"] = after(103, e=0)
    activity(mbz, 103)["availability"] = after(101)
    assert of(mbz, "CK-05") == [] and of(mbz, "CK-05", State.NOT_CHECKED) == []


def test_ck09_points_that_differ_a_missing_table_and_no_total(mbz: Doc) -> None:
    activity(mbz, 103)["marking_table"] = {"present": True, "points_total": 20}
    activity(mbz, 105)["marking_table"] = {"present": False, "points_total": None}
    activity(mbz, 106)["marking_table"] = {"present": True, "points_total": None}
    activity(mbz, 106)["idnumber"] = "wk-03-task"  # not a protected item
    messages = [r.message or "" for r in of(mbz, "CK-09")]
    assert "worth 20 points but is graded out of 40" in messages[0]
    assert "has no marking table" in messages[1]
    assert "cannot be added up" in messages[2]


def test_ck09_an_ungraded_assignment_is_not_checked(mbz: Doc) -> None:
    activity(mbz, 103)["grade_item"] = None
    activity(mbz, 103)["marking_table"] = {"present": False}
    assert of(mbz, "CK-09") == []
    result = of(mbz, "CK-09", State.NOT_CHECKED)[0]
    assert result.reason_code == "ungraded_assignment"


def test_ck13_a_waited_for_activity_without_tracking(mbz: Doc) -> None:
    activity(mbz, 103)["completion"] = {"tracking": "none"}
    (finding,) = of(mbz, "CK-13")
    assert finding.item is not None and finding.item.idnumber == "wk-01-task"
    assert finding.message is not None and "section 2" in finding.message


@pytest.mark.parametrize("e", [2, 3])
def test_ck05_a_circle_that_waits_for_passed_or_failed_is_not_proven(
    mbz: Doc, e: int
) -> None:
    activity(mbz, 101)["availability"] = after(103, e=e)
    activity(mbz, 103)["availability"] = after(101)
    assert of(mbz, "CK-05") == []
    assert len(of(mbz, "CK-05", State.NOT_CHECKED)) == 2


def test_ck05_an_item_of_a_larger_circle_is_not_dropped(mbz: Doc) -> None:
    # 101 and 103 wait for each other (proven); 105 joins them only through an "or" group.
    activity(mbz, 101)["availability"] = after(103)
    activity(mbz, 103)["availability"] = {
        "op": "&",
        "c": [after(101)["c"][0], {"op": "|", "c": [after(105)["c"][0]]}],
        "showc": [True, True],
    }
    activity(mbz, 105)["availability"] = after(103)
    assert len(of(mbz, "CK-05")) == 1
    left = of(mbz, "CK-05", State.NOT_CHECKED)
    # The example section 2 also waits inside the same circle, so it is listed too.
    assert activity(mbz, 105)["idnumber"] in [
        r.item.idnumber for r in left if r.item is not None
    ]


@pytest.mark.parametrize("e", [2, 3], ids=["passed", "failed"])
def test_ck05_the_unproven_message_also_names_passed_and_failed(
    mbz: Doc, e: int
) -> None:
    activity(mbz, 101)["availability"] = after(103, e=e)
    activity(mbz, 103)["availability"] = after(101, e=e)
    results = of(mbz, "CK-05", State.NOT_CHECKED)
    assert results
    assert all("'passed' or 'failed'" in (r.message or "") for r in results)


def test_ck05_an_item_beside_a_circle_still_gets_a_result(mbz: Doc) -> None:
    # Section 1 waits for its own activity 101, which itself waits for something outside.
    mbz["sections"][2]["availability"] = None
    mbz["sections"][3]["availability"] = None
    mbz["sections"][1]["availability"] = after(101)
    activity(mbz, 101)["availability"] = after(106)
    assert len(of(mbz, "CK-05")) == 1
    task = activity(mbz, 101)["idnumber"]
    assert [
        r for r in of(mbz, "CK-05", State.PASS) if r.item and r.item.idnumber == task
    ]


@pytest.mark.parametrize("idnumber", ["final-project", "course-feedback"])
def test_ck09_a_protected_item_is_not_checked(mbz: Doc, idnumber: str) -> None:
    activity(mbz, 106)["idnumber"] = "wk-03-task"
    activity(mbz, 103)["idnumber"] = idnumber
    activity(mbz, 103)["marking_table"] = {"present": False, "points_total": None}
    assert of(mbz, "CK-09") == []
    (result,) = of(mbz, "CK-09", State.NOT_CHECKED)
    assert result.reason_code == "protected_item"

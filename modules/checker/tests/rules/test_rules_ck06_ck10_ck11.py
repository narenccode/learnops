"""CK-06, CK-10 and CK-11 on B2 course models (FR-C-03; checker design §3.4).

Models are the B2 contract examples with one change each. This does not show that the B8.3
planted errors are found: that needs the .mbz model builder (FR-C-01), which does not exist.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from checker.rules import InvalidModel, Result, State, run_rules

REPO_ROOT = Path(__file__).resolve().parents[4]
EXAMPLES = REPO_ROOT / "contracts" / "examples" / "course-model.v1"
Doc = dict[str, Any]


def load(name: str) -> Doc:
    loaded: Doc = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return loaded


@pytest.fixture
def mbz() -> Doc:
    return load("from-mbz.json")


@pytest.fixture
def package() -> Doc:
    return load("from-package.json")


def guide(model: Doc) -> Doc:
    found: Doc = model["sections"][1]["activities"][0]  # page wk-01-guide
    return found


def practice(model: Doc) -> Doc:
    found: Doc = model["sections"][1]["activities"][1]  # h5p wk-01-practice
    return found


def task(model: Doc) -> Doc:
    found: Doc = model["sections"][1]["activities"][2]  # assignment wk-01-task
    return found


def of(model: Doc, rule: str, state: State = State.FINDING) -> list[Result]:
    return [r for r in run_rules(model) if r.rule == rule and r.state is state]


@pytest.mark.parametrize("name", ["from-mbz.json", "from-package.json"])
def test_the_contract_examples_have_no_finding(name: str) -> None:
    assert [r for r in run_rules(load(name)) if r.state is State.FINDING] == []


def test_every_finding_is_an_error_with_a_message_and_a_fix(mbz: Doc) -> None:
    guide(mbz)["idnumber"] = "wk-01-task"
    task(mbz)["marking_workflow"] = False
    practice(mbz)["grade_item"] = {"max_grade": 10}
    findings = [r for r in run_rules(mbz) if r.state is State.FINDING]
    assert [r.rule for r in findings] == ["CK-06", "CK-10", "CK-11"]
    for result in findings:
        assert result.severity == "error"
        assert result.message and result.fix_hint


def test_the_rules_do_not_change_the_model(mbz: Doc) -> None:
    before = copy.deepcopy(mbz)
    run_rules(mbz)
    assert mbz == before


def test_an_invalid_model_is_refused(mbz: Doc) -> None:
    del task(mbz)["grade_item"]
    with pytest.raises(InvalidModel) as refused:
        run_rules(mbz)
    assert refused.value.report.errors


# --- CK-06 ---------------------------------------------------------------------------------


def test_ck06_a_shared_idnumber_is_one_finding_naming_every_item(mbz: Doc) -> None:
    guide(mbz)["idnumber"] = "wk-01-task"
    (finding,) = of(mbz, "CK-06")
    assert finding.item.idnumber == "wk-01-task"
    assert finding.item.section == 1
    assert finding.message == (
        "The idnumber 'wk-01-task' is used by 2 items: Week 1 guide (wk-01-task), "
        "Week 1 task (wk-01-task)."
    )
    assert finding.fix_hint is not None and "wk-02-task" in finding.fix_hint


def test_ck06_a_section_and_an_activity_may_not_share_an_idnumber(mbz: Doc) -> None:
    mbz["sections"][2]["idnumber"] = "wk-01-task"
    (finding,) = of(mbz, "CK-06")
    assert "used by 2 items" in str(finding.message)
    assert "section 2 (Week 2" in str(finding.message)


@pytest.mark.parametrize(
    "bad", ["Week 1 Task", "wk--01", "-wk-01", "wk-01-", "wk_01", "wk-01\n", ""]
)
def test_ck06_an_idnumber_in_the_wrong_form_is_a_finding(mbz: Doc, bad: str) -> None:
    guide(mbz)["idnumber"] = bad
    (finding,) = of(mbz, "CK-06")
    assert finding.item.idnumber == bad
    assert finding.message == f"'{bad}' on Week 1 guide is not a valid idnumber."


def test_ck06_a_shared_invalid_idnumber_is_reported_for_both_reasons(mbz: Doc) -> None:
    guide(mbz)["idnumber"] = "Same"
    task(mbz)["idnumber"] = "Same"
    messages = [str(r.message) for r in of(mbz, "CK-06")]
    assert len(messages) == 3
    assert sum("used by 2 items" in m for m in messages) == 1
    assert sum("not a valid idnumber" in m for m in messages) == 2


def test_ck06_missing_idnumbers_are_not_judged(mbz: Doc) -> None:
    guide(mbz)["idnumber"] = None
    task(mbz)["idnumber"] = None
    results = [r for r in run_rules(mbz) if r.rule == "CK-06"]
    assert all(r.state is State.PASS and r.item.idnumber for r in results)


# --- CK-10 ---------------------------------------------------------------------------------


def test_ck10_a_graded_assignment_without_marking_workflow(mbz: Doc) -> None:
    task(mbz)["marking_workflow"] = False
    (finding,) = of(mbz, "CK-10")
    assert finding.item.idnumber == "wk-01-task"
    assert finding.message == (
        "Week 1 task (wk-01-task) does not use marking workflow, so a saved grade can reach "
        "learners before a mentor releases it."
    )
    assert finding.fix_hint is not None and "Use marking workflow" in finding.fix_hint


def test_ck10_an_assignment_without_idnumber_is_named_by_title_and_section(
    mbz: Doc,
) -> None:
    task(mbz)["idnumber"] = None
    task(mbz)["marking_workflow"] = False
    (finding,) = of(mbz, "CK-10")
    assert str(finding.message).startswith("Week 1 task (section 1) does not")


def test_ck10_an_item_without_title_is_still_named(mbz: Doc) -> None:
    task(mbz)["title"] = None
    task(mbz)["marking_workflow"] = False
    (finding,) = of(mbz, "CK-10")
    assert str(finding.message).startswith("Untitled assignment (wk-01-task)")


@pytest.mark.parametrize("workflow", [False, None])
def test_ck10_an_ungraded_assignment_is_not_judged(
    mbz: Doc, workflow: bool | None
) -> None:
    task(mbz)["grade_item"] = None
    task(mbz)["marking_workflow"] = workflow
    assert [
        r for r in run_rules(mbz) if r.rule == "CK-10" and r.item.section == 1
    ] == []


def test_ck10_an_unknown_marking_workflow_is_not_checked(mbz: Doc) -> None:
    task(mbz)["marking_workflow"] = None
    (result,) = of(mbz, "CK-10", State.NOT_CHECKED)
    assert result.reason_code == "null_value"
    assert "Week 1 task (wk-01-task)" in str(result.message)
    assert of(mbz, "CK-10") == []


def test_ck10_a_package_model_is_not_checked(package: Doc) -> None:
    results = [r for r in run_rules(package) if r.rule == "CK-10"]
    assert results
    assert {(r.state, r.reason_code) for r in results} == {
        (State.NOT_CHECKED, "package_model_lacks_data")
    }


# --- CK-11 ---------------------------------------------------------------------------------


@pytest.mark.parametrize("points", [10, 0])
def test_ck11_a_practice_activity_with_a_grade_item(mbz: Doc, points: int) -> None:
    practice(mbz)["grade_item"] = {"max_grade": points}
    (finding,) = of(mbz, "CK-11")
    assert finding.item.idnumber == "wk-01-practice"
    assert finding.message == (
        "The practice activity Week 1 practice (wk-01-practice) has a grade item; "
        "practice must stay ungraded."
    )
    assert finding.fix_hint is not None and "PRD B7" in finding.fix_hint


def test_ck11_judges_only_h5p(mbz: Doc) -> None:
    guide(mbz)["grade_item"] = {"max_grade": 10}
    assert of(mbz, "CK-11") == []


def test_ck11_also_applies_to_a_package_model(package: Doc) -> None:
    activity = package["sections"][1]["activities"][0]
    activity["type"] = "h5p"  # the package example has no practice activity of its own
    activity["grade_item"] = {"max_grade": 10}
    (finding,) = of(package, "CK-11")
    assert finding.item.idnumber == activity["idnumber"]


def test_ck06_two_identical_items_give_one_finding(mbz: Doc) -> None:
    mbz["sections"][1]["activities"].append(copy.deepcopy(task(mbz)))
    (finding,) = of(mbz, "CK-06")
    assert "used by 2 items" in str(finding.message)


def test_ck06_holders_with_the_same_title_are_told_apart_by_section(mbz: Doc) -> None:
    mbz["sections"][2]["activities"].append(copy.deepcopy(task(mbz)))
    (finding,) = of(mbz, "CK-06")
    assert "Week 1 task (wk-01-task) in section 1" in str(finding.message)
    assert "Week 1 task (wk-01-task) in section 2" in str(finding.message)

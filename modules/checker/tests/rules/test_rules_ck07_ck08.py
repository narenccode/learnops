"""CK-07 and CK-08 on small made-up B2 course models (FR-C-03; checker design §3.4).

The B8.3 lab backups are not in Git, so nothing here runs them.
"""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

import pytest

from checker.rules import InvalidModel, Result, State, run_rules

Doc = dict[str, Any]
TEMPLATE_FIRST_CMID = 500


def activity(cmid: int, idnumber: str | None, kind: str = "page", **over: Any) -> Doc:
    data: Doc = {
        "type": kind,
        "idnumber": idnumber,
        "cmid": cmid,
        "title": f"Item {idnumber}",
        "visible": True,
        "availability": None,
        "completion": {"tracking": "manual"},
        "grade_item": None,
    }
    if kind == "assignment":
        data["grade_item"] = {"max_grade": 100}
        data["marking_workflow"] = True
        data["marking_table"] = {"present": True, "points_total": 100}
    return {**data, **over}


def course(first_cmid: int = 10) -> Doc:
    """A merged course: one weekly page and the two protected items.

    `first_cmid` moves every cmid, because two models never share them (decision 0003 #4).
    """
    week = activity(first_cmid, "wk-01-guide")
    final = activity(
        first_cmid + 1,
        "final-project",
        "assignment",
        availability={
            "op": "&",
            "c": [{"type": "completion", "cm": first_cmid, "e": 1}],
            "showc": [True],
        },
    )
    feedback = activity(first_cmid + 2, "course-feedback", "feedback")
    done = [
        {"type": "activity", "cmid": first_cmid + 1, "idnumber": "final-project"},
        {"type": "activity", "cmid": first_cmid + 2, "idnumber": "course-feedback"},
    ]
    return {
        "schema": "learnops.course-model/v1",
        "source": {"kind": "mbz", "mode": "full", "timezone": None},
        "course": {"shortname": "demo", "fullname": "Demo", "completion_enabled": True},
        "sections": [
            {
                "number": 1,
                "idnumber": None,
                "title": "Week 1",
                "visible": True,
                "availability": None,
                "activities": [week, final, feedback],
            }
        ],
        "course_completion": {"criteria": done},
        "badges": [
            {
                "name": "Finisher",
                "criteria": [{"type": "course", "cmid": None, "idnumber": None}],
            }
        ],
    }


def template() -> Doc:
    return course(TEMPLATE_FIRST_CMID)


def items(model: Doc) -> list[Doc]:
    found: list[Doc] = model["sections"][0]["activities"]
    return found


def final_project(model: Doc) -> Doc:
    return items(model)[1]


def as_package(model: Doc) -> Doc:
    model["source"] = {"kind": "package", "mode": "sections-only", "timezone": "UTC"}
    model["course_completion"] = model["badges"] = None
    return model


def of(rule: str, model: Doc, **options: Any) -> list[Result]:
    return [r for r in run_rules(model, **options) if r.rule == rule]


def findings(rule: str, model: Doc, **options: Any) -> list[str]:
    found = of(rule, model, **options)
    return [r.message or "" for r in found if r.state is State.FINDING]


def reasons(rule: str, model: Doc, **options: Any) -> list[str | None]:
    found = of(rule, model, **options)
    return [r.reason_code for r in found if r.state is State.NOT_CHECKED]


# CK-07


def test_an_unchanged_course_passes_although_every_cmid_differs() -> None:
    results = of("CK-07", course(), reference=template())
    # two protected items, the course completion criteria and one badge
    assert [r.state for r in results] == [State.PASS] * 4


def test_changed_points_are_reported_with_old_and_new_value() -> None:
    model = course()
    final_project(model)["grade_item"] = {"max_grade": Decimal("80")}
    [message] = findings("CK-07", model, reference=template())
    assert "final-project" in message and "100" in message and "80" in message


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "Capstone"),
        ("type", "page"),
        ("visible", False),
        ("completion", {"tracking": "none"}),
        ("availability", None),
        ("grade_item", None),
    ],
)
def test_each_compared_field_gives_a_finding(field: str, value: Any) -> None:
    model = course()
    final_project(model)[field] = value
    results = of("CK-07", model, reference=template())
    [found] = [r for r in results if r.state is State.FINDING]
    assert found.item is not None and found.item.idnumber == "final-project"
    assert field in (found.message or "")


def test_an_unlock_rule_pointing_at_another_activity_is_a_change() -> None:
    model = course()
    final_project(model)["availability"]["c"][0]["cm"] = 12  # course-feedback
    [message] = findings("CK-07", model, reference=template())
    assert "availability" in message


def test_a_grade_condition_id_cannot_be_compared_between_models() -> None:
    model, reference = course(), template()
    for doc, grade_id in ((model, 7), (reference, 900)):
        final_project(doc)["availability"] = {
            "op": "&",
            "c": [{"type": "grade", "id": grade_id, "min": 50}],
            "showc": [True],
        }
    assert findings("CK-07", model, reference=reference) == []
    assert reasons("CK-07", model, reference=reference) == ["unsupported_condition"]


def test_a_visibility_the_model_does_not_carry_is_not_checked() -> None:
    model = course()
    final_project(model)["visible"] = None
    assert findings("CK-07", model, reference=template()) == []
    assert reasons("CK-07", model, reference=template()) == ["null_value"]


@pytest.mark.parametrize("with_reference", [True, False])
def test_a_missing_protected_item_is_reported(with_reference: bool) -> None:
    model = course()
    del items(model)[2]  # course-feedback
    model["course_completion"]["criteria"].pop()
    reference = template() if with_reference else None
    messages = findings("CK-07", model, reference=reference)
    assert any("course-feedback" in m and "missing" in m for m in messages)


def test_a_duplicated_protected_item_is_reported() -> None:
    model = course()
    items(model).append(activity(99, "final-project", "assignment"))
    [message] = findings("CK-07", model)
    assert "final-project" in message and "2 times" in message


def test_without_a_reference_model_the_comparison_is_not_checked() -> None:
    assert findings("CK-07", course()) == []
    # both items, and the criteria together
    assert reasons("CK-07", course()) == ["no_reference_model"] * 3


def test_a_configured_protected_idnumber_is_judged_too() -> None:
    [message] = findings("CK-07", course(), protected_idnumbers=["house-rules"])
    assert "house-rules" in message


def test_a_template_without_the_item_cannot_judge_a_change() -> None:
    reference = template()
    del items(reference)[2]
    reference["course_completion"]["criteria"].pop()
    results = of("CK-07", course(), reference=reference)
    [skipped] = [r for r in results if r.state is State.NOT_CHECKED]
    assert skipped.reason_code == "reference_lacks_item"


def test_a_package_is_not_checked_because_it_may_not_hold_protected_items() -> None:
    model = as_package(course())
    del items(model)[1:]
    [result] = of("CK-07", model, reference=template())
    assert result.state is State.NOT_CHECKED
    assert result.reason_code == "package_model_lacks_data"


def test_an_added_or_removed_criterion_is_a_change() -> None:
    added = course()
    added["course_completion"]["criteria"].append(
        {"type": "activity", "cmid": 10, "idnumber": "wk-01-guide"}
    )
    [message] = findings("CK-07", added, reference=template())
    assert "wk-01-guide" in message
    removed = course()
    removed["course_completion"]["criteria"].pop()
    [message] = findings("CK-07", removed, reference=template())
    assert "course-feedback" in message


def test_a_missing_or_changed_template_badge_is_reported() -> None:
    gone = course()
    gone["badges"] = []
    [message] = findings("CK-07", gone, reference=template())
    assert "Finisher" in message
    changed = course()
    changed["badges"][0]["criteria"] = []
    [message] = findings("CK-07", changed, reference=template())
    assert "Finisher" in message


def test_an_extra_badge_of_the_course_is_not_judged() -> None:
    model = course()
    model["badges"].append({"name": "Week 1", "criteria": []})
    assert findings("CK-07", model, reference=template()) == []


def test_a_broken_criterion_belongs_to_ck08_alone() -> None:
    # The B8.3 CK-08 case: one criterion's cmid points nowhere and its idnumber is absent.
    model = course()
    model["course_completion"]["criteria"][0] = {"type": "activity", "cmid": 999}
    assert findings("CK-07", model, reference=template()) == []
    assert len(findings("CK-08", model)) == 1


def test_a_deleted_protected_activity_gives_one_finding_from_each_rule() -> None:
    model = course()
    del items(model)[1]
    assert len(findings("CK-07", model, reference=template())) == 1
    assert len(findings("CK-08", model)) == 1


def test_an_invalid_reference_model_stops_the_run() -> None:
    with pytest.raises(InvalidModel):
        run_rules(course(), reference={"schema": "learnops.course-model/v1"})


def test_the_models_are_not_changed() -> None:
    model, reference = course(), template()
    before = copy.deepcopy((model, reference))
    run_rules(model, reference=reference)
    assert (model, reference) == before


# CK-08


@pytest.mark.parametrize("place", ["course_completion", "badge"])
@pytest.mark.parametrize(
    ("criterion", "broken"),
    [
        ({"type": "course", "cmid": None, "idnumber": None}, None),
        ({"type": "activity", "cmid": 10}, None),
        ({"type": "activity", "idnumber": "wk-01-guide"}, None),
        ({"type": "activity", "cmid": 999, "idnumber": None}, "999"),
        ({"type": "activity", "cmid": None, "idnumber": "old-quiz"}, "old-quiz"),
    ],
)
def test_only_a_present_reference_to_nothing_is_reported(
    place: str, criterion: Doc, broken: str | None
) -> None:
    model = course()
    holder = model["badges"][0] if place == "badge" else model["course_completion"]
    holder["criteria"] = [criterion]
    messages = findings("CK-08", model)
    if broken is None:
        assert messages == []
    else:
        [message] = messages
        assert broken in message
        assert ("Finisher" in message) == (place == "badge")


def test_a_package_has_no_criteria_to_check() -> None:
    assert reasons("CK-08", as_package(course())) == ["package_model_lacks_data"]


def test_a_backup_without_completion_says_what_was_not_checked() -> None:
    model = course()
    model["course_completion"] = None
    assert reasons("CK-08", model) == ["null_value"]
    assert findings("CK-08", model) == []


# A course that was not made from the template (guide, PR #61, answer A7; B8.2 README)


def test_a_course_that_never_held_the_template_is_not_applied() -> None:
    model = course()
    del items(model)[1:]
    model["course_completion"] = {"criteria": []}
    model["badges"] = []
    for rule, reason in (("CK-07", "no_protected_items"), ("CK-08", "no_criteria")):
        [result] = of(rule, model)
        assert result.state is State.NOT_CHECKED
        assert result.reason_code == reason


def test_a_template_given_for_such_a_course_reports_what_is_missing() -> None:
    model = course()
    del items(model)[1:]
    model["course_completion"] = {"criteria": []}
    model["badges"] = []
    assert len(findings("CK-07", model, reference=template())) == 4


def test_ck09_does_not_judge_a_configured_protected_item() -> None:
    model = course()
    task = activity(99, "capstone", "assignment", marking_table={"present": False})
    model["sections"][0]["activities"].append(task)
    for configured, expected in ((["capstone"], "protected_item"), ([], None)):
        (result,) = [
            r
            for r in run_rules(model, protected_idnumbers=configured)
            if r.rule == "CK-09" and r.item and r.item.idnumber == "capstone"
        ]
        assert result.reason_code == expected


def ck07_of(model: Doc, reference: Doc) -> list[Result]:
    return [r for r in run_rules(model, reference=reference) if r.rule == "CK-07"]


def outcomes(results: list[Result]) -> set[tuple[State, str | None]]:
    return {(r.state, r.reason_code) for r in results if r.item is None}


@pytest.mark.parametrize("key", ["course_completion", "badges"])
def test_a_template_without_criteria_data_says_nothing_was_compared(key: str) -> None:
    reference = template()
    reference[key] = None
    assert (State.NOT_CHECKED, "null_value") in outcomes(ck07_of(course(), reference))


@pytest.mark.parametrize("reverse", [False, True])
def test_two_badges_with_one_name_are_compared_one_by_one(reverse: bool) -> None:
    model, reference = course(), template()
    for doc in (model, reference):
        final = items(doc)[1]["cmid"]
        second = [{"type": "activity", "cmid": final, "idnumber": "final-project"}]
        doc["badges"].append({"name": "Finisher", "criteria": second})
    if reverse:
        model["badges"].reverse()
    assert {r.state for r in ck07_of(model, reference)} == {State.PASS}


def test_one_of_two_badges_with_one_name_going_missing_is_found() -> None:
    reference = template()
    reference["badges"].append(copy.deepcopy(reference["badges"][0]))
    found = [r for r in ck07_of(course(), reference) if r.state is State.FINDING]
    assert len(found) == 1 and "missing" in (found[0].message or "")


def test_a_template_criterion_that_points_nowhere_is_not_judged() -> None:
    reference = template()
    reference["course_completion"]["criteria"][0] = {
        "type": "activity",
        "cmid": 999,
        "idnumber": None,
    }
    assert (State.NOT_CHECKED, "reference_lacks_item") in outcomes(
        ck07_of(course(), reference)
    )


def test_a_course_without_completion_data_is_not_called_changed() -> None:
    model = course()
    model["course_completion"] = None
    results = ck07_of(model, template())
    assert (State.NOT_CHECKED, "null_value") in outcomes(results)
    assert not [r for r in results if r.state is State.FINDING]


def test_a_template_holding_the_item_twice_cannot_judge_it() -> None:
    reference = template()
    items(reference).append(activity(900, "final-project", "assignment"))
    codes = {(r.state, r.reason_code) for r in ck07_of(course(), reference)}
    assert (State.NOT_CHECKED, "reference_lacks_item") in codes


@pytest.mark.parametrize("kind", ["group", "grouping"])
def test_a_group_condition_id_cannot_be_compared_between_models(kind: str) -> None:
    model, reference = course(), template()
    for doc, local in ((model, 3), (reference, 8)):
        items(doc)[1]["availability"] = {
            "op": "&",
            "c": [{"type": kind, "id": local}],
            "showc": [True],
        }
    codes = {(r.state, r.reason_code) for r in ck07_of(model, reference)}
    assert (State.NOT_CHECKED, "unsupported_condition") in codes
    assert State.FINDING not in {state for state, _ in codes}


def test_the_previous_activity_marker_is_the_same_in_every_model() -> None:
    model, reference = course(), template()
    for doc in (model, reference):
        items(doc)[1]["availability"]["c"][0]["cm"] = -1
    assert {r.state for r in ck07_of(model, reference)} == {State.PASS}


def test_a_broken_criterion_does_not_hide_a_removed_one_of_another_type() -> None:
    model = course()
    criteria = model["course_completion"]["criteria"]
    criteria[1] = {"type": "course", "cmid": 999, "idnumber": None}
    found = [r for r in ck07_of(model, template()) if r.state is State.FINDING]
    assert len(found) == 1 and "removed" in (found[0].message or "")

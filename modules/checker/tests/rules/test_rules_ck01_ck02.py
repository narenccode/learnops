"""CK-01, CK-02 and the learner-path simulation on B2 course models (FR-C-02, FR-C-03; checker
design §3.4, §3.5). Models are the .mbz contract example with changes shaped like B8.3 variants."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from checker.rules import Result, State, parse_model, run_rules
from checker.rules.ck01 import MAX_ITEMS
from checker.rules.simulate import simulate

EXAMPLES = (
    Path(__file__).resolve().parents[4] / "contracts" / "examples" / "course-model.v1"
)
RUN = date(2026, 12, 5)
Doc = dict[str, Any]


@pytest.fixture
def mbz() -> Doc:
    loaded: Doc = parse_model((EXAMPLES / "from-mbz.json").read_text(encoding="utf-8"))
    return loaded


def activity(model: Doc, cmid: int) -> Doc:
    found: Doc = next(
        a for s in model["sections"] for a in s["activities"] if a["cmid"] == cmid
    )
    return found


def group(*conditions: Doc, op: str = "&") -> Doc:
    return {"op": op, "c": list(conditions)}


def done(cm: int, e: int = 1) -> Doc:
    return {"type": "completion", "cm": cm, "e": e}


def when(d: str, year: int) -> Doc:
    return {
        "type": "date",
        "d": d,
        "t": int(datetime(year, 1, 1, tzinfo=UTC).timestamp()),
    }


def ck01(model: Doc, name: str) -> Result:
    (found,) = [
        r for r in run_rules(model, as_of=RUN)
        if r.rule == "CK-01" and r.item and r.item.idnumber == name
    ]  # fmt: skip
    return found


def findings(model: Doc, rule: str) -> list[str | None]:
    return [
        r.item.idnumber for r in run_rules(model, as_of=RUN)
        if r.rule == rule and r.state is State.FINDING and r.item
    ]  # fmt: skip


def test_every_item_of_the_example_is_reachable_and_the_path_is_in_order(
    mbz: Doc,
) -> None:
    results = [r for r in run_rules(mbz, as_of=RUN) if r.rule == "CK-01"]
    assert {r.state for r in results} == {State.PASS}
    path = simulate(mbz, RUN).opened
    assert path.index((1, 2)) < path.index((2, -1)) < path.index((3, -1))


@pytest.mark.parametrize(
    "condition,state",
    [
        (group(when("<", 2020)), State.FINDING),
        (group(when("<", 2090)), State.PASS),
        (group(when(">=", 2090)), State.PASS),
        (group(when(">=", 2092), when("<", 2091)), State.FINDING),
        (group(when("<", 2020), {"type": "grade"}), State.FINDING),
        (group(when("<", 2020), {"type": "grade"}, op="|"), State.NOT_CHECKED),
        (group(when("<", 2020), op="!&"), State.NOT_CHECKED),
        (group(done(101, e=0)), State.NOT_CHECKED),  # next to the section's own wait
        (group(done(101, e=2)), State.NOT_CHECKED),
    ],
)
def test_ck01_judges_conditions_in_three_values(
    mbz: Doc, condition: Doc, state: State
) -> None:
    activity(mbz, 104)["availability"] = condition
    assert ck01(mbz, "wk-02-guide").state is state


def test_ck01_a_closed_target_makes_its_dependant_a_finding_too(mbz: Doc) -> None:
    activity(mbz, 103)["availability"] = group(when("<", 2020))
    assert {"wk-01-task", "wk-02-guide", "wk-02-task"} <= set(findings(mbz, "CK-01"))


@pytest.mark.parametrize(
    "change,rule",
    [
        ({"availability": group(done(999))}, "CK-04"),
        ({"completion": {"tracking": "none"}}, "CK-13"),
        (
            {
                "completion": {"tracking": "automatic", "use_grade": True},
                "grade_item": None,
            },
            "CK-02",
        ),
        ({"availability": group(done(105))}, "CK-05"),
    ],
)
def test_ck01_the_root_cause_is_reported_once(mbz: Doc, change: Doc, rule: str) -> None:
    activity(mbz, 103).update(change)
    assert findings(mbz, "CK-01") == [] and findings(mbz, rule) != []
    later = ck01(mbz, "final-project")  # two steps behind the cause
    assert later.state is State.EXPLAINED and later.explained_by == (rule,)


@pytest.mark.parametrize(
    "change,code",
    [
        ({"visible": False}, "hidden_item"),
        (
            {"completion": {"tracking": "automatic", "use_grade": True}},
            "grade_based_completion",
        ),
        ({"visible": None}, "null_value"),
    ],
)
def test_ck01_what_cannot_be_known_is_not_checked(
    mbz: Doc, change: Doc, code: str
) -> None:
    activity(mbz, 103).update(change)
    result = ck01(mbz, "wk-02-guide")
    assert result.state is State.NOT_CHECKED and result.reason_code == code
    assert findings(mbz, "CK-01") == []


def test_a_hidden_item_is_not_judged(mbz: Doc) -> None:
    mbz["sections"][3]["visible"] = False
    judged = [
        r.item.section
        for r in run_rules(mbz, as_of=RUN)
        if r.rule == "CK-01" and r.item
    ]
    assert 3 not in judged


@pytest.mark.parametrize(
    "kind,completion,state",
    [
        ("page", {"tracking": "automatic", "submit": True}, State.FINDING),
        ("page", {"tracking": "automatic", "pass_grade": True}, State.FINDING),
        ("quiz", {"tracking": "automatic", "submit": True}, State.NOT_CHECKED),
        ("assignment", {"tracking": "automatic", "submit": True}, State.PASS),
    ],
)
def test_ck02_a_rule_the_activity_cannot_meet(
    mbz: Doc, kind: str, completion: Doc, state: State
) -> None:
    target = activity(mbz, 103 if kind == "assignment" else 101)
    target.update(type=kind, completion=completion)
    found = [
        r for r in run_rules(mbz, as_of=RUN)
        if r.rule == "CK-02" and r.item and r.item.idnumber == target["idnumber"]
    ]  # fmt: skip
    assert [r.state for r in found] == [state]


def test_ck02_ignores_conditions_that_tracking_does_not_apply(mbz: Doc) -> None:
    activity(mbz, 101)["completion"] = {"tracking": "manual", "submit": True}
    assert findings(mbz, "CK-02") == []


def test_ck01_a_closing_window_next_to_a_completion_is_not_proven(mbz: Doc) -> None:
    activity(mbz, 103)["availability"] = group(when(">=", 2090))
    activity(mbz, 104)["availability"] = group(done(103), when("<", 2080))
    assert ck01(mbz, "wk-02-guide").state is State.NOT_CHECKED


def test_ck01_a_section_window_and_an_activity_window_must_overlap(mbz: Doc) -> None:
    mbz["sections"][2]["availability"] = group(when("<", 2080))
    activity(mbz, 104)["availability"] = group(group(when(">=", 2090)))
    assert ck01(mbz, "wk-02-guide").state is State.FINDING


def test_ck01_two_sections_that_wait_for_each_other_are_explained(mbz: Doc) -> None:
    mbz["sections"][2]["availability"] = group(done(106))
    for name in ("wk-02-guide", "wk-02-task", "final-project", "course-feedback"):
        assert ck01(mbz, name).explained_by == ("CK-05",), name
    assert findings(mbz, "CK-01") == []
    (circle,) = [
        r
        for r in run_rules(mbz, as_of=RUN)
        if r.rule == "CK-05" and r.state is State.FINDING
    ]
    assert circle.item is not None and circle.item.section == 2


def test_ck01_not_yet_complete_alone_is_reachable(mbz: Doc) -> None:
    activity(mbz, 102)["availability"] = group(done(101, e=0))
    assert ck01(mbz, "wk-01-practice").state is State.PASS


def before(moment: datetime) -> Doc:
    return {"type": "date", "d": "<", "t": int(moment.timestamp())}


def test_ck01_a_window_ending_as_the_run_day_starts_is_closed(mbz: Doc) -> None:
    # Only a package model names its site timezone (B2).
    mbz["source"] = {"kind": "package", "mode": "full", "timezone": "Asia/Kolkata"}
    start = datetime(RUN.year, RUN.month, RUN.day, tzinfo=ZoneInfo("Asia/Kolkata"))
    activity(mbz, 104)["availability"] = group(before(start))
    assert ck01(mbz, "wk-02-guide").state is State.FINDING


def test_ck01_without_a_timezone_the_same_window_is_not_known(mbz: Doc) -> None:
    start = datetime(RUN.year, RUN.month, RUN.day, tzinfo=UTC)
    activity(mbz, 104)["availability"] = group(before(start))
    assert ck01(mbz, "wk-02-guide").state is State.NOT_CHECKED


def test_ck01_manual_completion_opens_the_next_item(mbz: Doc) -> None:
    activity(mbz, 102)["availability"] = group(done(101))
    assert ck01(mbz, "wk-01-practice").state is State.PASS


def test_ck01_windows_that_touch_at_one_instant_are_not_proven_open(mbz: Doc) -> None:
    activity(mbz, 101)["availability"] = group(when(">=", 2090))
    activity(mbz, 102)["availability"] = group(done(101), when("<", 2090))
    assert ck01(mbz, "wk-01-practice").state is State.NOT_CHECKED


def test_ck01_a_circle_through_or_groups_is_reported(mbz: Doc) -> None:
    activity(mbz, 102)["completion"] = {"tracking": "manual"}
    activity(mbz, 101)["availability"] = group(done(102), op="|")
    activity(mbz, 102)["availability"] = group(done(101), op="|")
    for name in ("wk-01-guide", "wk-01-practice"):
        assert ck01(mbz, name).state in (State.FINDING, State.EXPLAINED)


def add_chain(model: Doc, length: int) -> None:
    """Pages behind a closed one, each waiting for the one before."""
    first = activity(model, 101)
    previous = 0
    for number in range(length):
        cmid = 10_000 + number
        rule = group(done(previous)) if previous else group(when("<", 2020))
        page = {
            **first,
            "cmid": cmid,
            "idnumber": f"chain-{number}",
            "availability": rule,
        }
        model["sections"][1]["activities"].append(page)
        previous = cmid


@pytest.mark.parametrize("length", [400, MAX_ITEMS])
def test_ck01_a_course_it_cannot_follow_is_not_checked(mbz: Doc, length: int) -> None:
    add_chain(mbz, length)
    (only,) = [r for r in run_rules(mbz, as_of=RUN) if r.rule == "CK-01"]
    assert (only.state, only.reason_code) == (State.NOT_CHECKED, "course_too_large")

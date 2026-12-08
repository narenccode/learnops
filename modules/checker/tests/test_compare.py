"""The course-model comparison and `checker diff` (FR-C-05; checker design §3.7, §6.2).

Models are the B2 contract examples with small changes. No model built from a real course has
been compared: the model builders are not merged.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from checker.cli import main
from checker.compare import Comparison, compare

EXAMPLES = (
    Path(__file__).resolve().parents[3] / "contracts" / "examples" / "course-model.v1"
)
Doc = dict[str, Any]


def load(name: str) -> Doc:
    loaded: Doc = json.loads(
        (EXAMPLES / name).read_text(encoding="utf-8"), parse_float=Decimal
    )
    return loaded


@pytest.fixture
def a() -> Doc:
    return load("from-mbz.json")


@pytest.fixture
def b(a: Doc) -> Doc:
    return copy.deepcopy(a)


def activity(model: Doc, idnumber: str) -> Doc:
    for section in model["sections"]:
        for found in section["activities"]:
            if found["idnumber"] == idnumber:
                result: Doc = found
                return result
    raise AssertionError(idnumber)


def found(comparison: Comparison) -> list[tuple[str, str | None, str]]:
    return [
        (d.kind, d.item.idnumber if d.item else None, d.field)
        for d in comparison.differences
    ]


def skipped(comparison: Comparison) -> list[tuple[str, str]]:
    return [(s.field, s.reason) for s in comparison.not_compared]


def test_a_model_is_equal_to_itself(a: Doc, b: Doc) -> None:
    result = compare(a, b)
    assert result.equal and result.differences == [] and result.not_compared == []


def test_internal_ids_are_never_compared(a: Doc, b: Doc) -> None:
    for section in b["sections"]:
        for item in section["activities"]:
            item["cmid"] += 5000
    for rule in (b["sections"][2], b["sections"][3]):
        rule["availability"]["c"][0]["cm"] += 5000
    for holder in (b["course_completion"], *b["badges"]):
        for criterion in holder["criteria"]:
            criterion["cmid"] += 5000
    assert compare(a, b).equal


def test_previous_activity_equals_the_activity_it_means(a: Doc, b: Doc) -> None:
    b["sections"][2]["availability"]["c"][0]["cm"] = -1  # 103 is the previous one
    assert compare(a, b).equal


@pytest.mark.parametrize(
    ("field", "value", "reported"),
    [
        ("type", "url", "type"),
        ("title", "Renamed", "title"),
        ("visible", False, "visible"),
        ("completion", {"tracking": "manual"}, "completion"),
        ("grade_item", {"max_grade": 41}, "grade_item.max_grade"),
        ("grade_item", None, "grade_item"),
        ("marking_workflow", False, "marking_workflow"),
        (
            "marking_table",
            {"present": True, "points_total": 39},
            "marking_table.points_total",
        ),
        (
            "availability",
            {"op": "&", "c": [{"type": "date", "d": ">=", "t": 1}]},
            "availability",
        ),
    ],
)
def test_each_activity_field_is_compared(
    a: Doc, b: Doc, field: str, value: object, reported: str
) -> None:
    activity(b, "wk-01-task")[field] = value
    assert found(compare(a, b)) == [("changed", "wk-01-task", reported)]


def test_a_changed_date_in_an_unlock_rule_is_a_difference(a: Doc, b: Doc) -> None:
    for model, t in ((a, 1000), (b, 2000)):
        model["sections"][1]["availability"] = {
            "op": "&",
            "c": [{"type": "date", "d": ">=", "t": t}],
        }
    assert found(compare(a, b)) == [("changed", None, "availability")]


@pytest.mark.parametrize(
    ("field", "value"),
    [("title", "Renamed"), ("visible", False), ("availability", None)],
)
def test_section_fields_are_compared(a: Doc, b: Doc, field: str, value: object) -> None:
    b["sections"][2][field] = value
    (difference,) = compare(a, b).differences
    assert difference.field == field and difference.item is not None
    assert difference.item.section == 2


def test_an_unlock_rule_on_another_activity_is_a_difference(a: Doc, b: Doc) -> None:
    b["sections"][3]["availability"]["c"][0]["cm"] = 103
    (difference,) = compare(a, b).differences
    assert (difference.a["c"][0]["cm"], difference.b["c"][0]["cm"]) == (
        "wk-02-task",
        "wk-01-task",
    )


def test_a_reference_to_nothing_is_not_compared_and_not_equal_by_guess(
    a: Doc, b: Doc
) -> None:
    b["sections"][3]["availability"]["c"][0]["cm"] = 999
    assert ("availability", "reference_unresolved") in skipped(compare(a, b))


def test_a_database_id_in_a_rule_is_ignored_and_said(a: Doc, b: Doc) -> None:
    for model, number in ((a, 1), (b, 2)):
        model["sections"][1]["availability"] = {
            "op": "&",
            "c": [{"type": "grade", "id": number, "min": 50}],
        }
    result = compare(a, b)
    assert result.equal
    assert ("availability", "database_id_ignored") in skipped(result)


def test_added_removed_and_moved_activities(a: Doc, b: Doc) -> None:
    page = b["sections"][1]["activities"].pop(0)  # wk-01-guide
    b["sections"][2]["activities"].append(page)
    activity(b, "wk-02-guide")["idnumber"] = "wk-02-reading"
    assert sorted(found(compare(a, b))) == [
        ("added", "wk-02-reading", "activity"),
        ("moved", "wk-01-guide", "section"),
        ("removed", "wk-02-guide", "activity"),
    ]


def test_a_changed_order_names_only_the_item_that_moved(a: Doc, b: Doc) -> None:
    items = b["sections"][1]["activities"]
    items.append(items.pop(0))
    assert found(compare(a, b)) == [("moved", "wk-01-guide", "order")]


def test_a_renumbered_section_is_removed_and_added(a: Doc, b: Doc) -> None:
    b["sections"][3]["number"] = 9
    kinds = [(d.kind, d.field) for d in compare(a, b).differences]
    assert ("removed", "section") in kinds and ("added", "section") in kinds
    assert kinds.count(("moved", "section")) == 2  # its two activities


@pytest.mark.parametrize("idnumber", [None, "wk-01-guide"], ids=["none", "twice"])
def test_an_activity_that_cannot_be_matched_is_listed_not_guessed(
    a: Doc, b: Doc, idnumber: str | None
) -> None:
    activity(b, "wk-02-guide")["idnumber"] = idnumber
    result = compare(a, b)
    assert result.unmatched_b and not result.equal


def test_points_are_compared_exactly(a: Doc, b: Doc) -> None:
    activity(b, "wk-01-task")["grade_item"]["max_grade"] = Decimal("40.00000")
    assert compare(a, b).equal
    activity(b, "wk-01-task")["grade_item"]["max_grade"] = Decimal("40.00001")
    assert not compare(a, b).equal


def test_what_one_model_does_not_say_is_not_compared(a: Doc, b: Doc) -> None:
    activity(b, "wk-01-task")["marking_workflow"] = None
    b["sections"][1]["visible"] = None
    b["course_completion"] = None
    b["badges"] = None
    result = compare(a, b)
    assert result.equal
    assert sorted(skipped(result)) == [
        ("badges", "not_stated"),
        ("course_completion", "not_stated"),
        ("marking_workflow", "not_stated"),
        ("visible", "not_stated"),
    ]


def test_course_name_completion_setting_and_target(a: Doc, b: Doc) -> None:
    b["course"]["fullname"] = "Another name"
    b["course"]["completion_enabled"] = False
    a["course"]["total_points"], b["course"]["total_points"] = 100, 120
    assert [d.field for d in compare(a, b).differences] == [
        "course.fullname",
        "course.completion_enabled",
        "course.total_points",
    ]


def test_criteria_and_badges(a: Doc, b: Doc) -> None:
    b["course_completion"]["criteria"].pop()
    b["badges"].append({"name": "Extra", "criteria": []})
    assert [(d.kind, d.field) for d in compare(a, b).differences] == [
        ("changed", "course_completion.criteria"),
        ("added", "badge 'Extra'"),
    ]


def test_media_is_compared_only_between_the_same_kind_of_input(a: Doc, b: Doc) -> None:
    activity(b, "wk-01-guide")["media_refs"] = ["other.png"]
    assert [d.field for d in compare(a, b).differences] == ["media_refs"]
    mixed = compare(load("from-package.json"), a)
    assert ("media_refs", "input_kinds_differ") in skipped(mixed)
    assert "media_refs" not in [d.field for d in mixed.differences]


def test_the_models_are_not_changed(a: Doc, b: Doc) -> None:
    before = copy.deepcopy(a)
    compare(a, b)
    assert a == before and b == before


# --- the command ----------------------------------------------------------------------------


def write(tmp_path: Path, name: str, model: Doc) -> str:
    path = tmp_path / name
    path.write_text(json.dumps(model, default=float), encoding="utf-8")
    return str(path)


def test_exit_0_when_equal_and_1_when_not(
    a: Doc, b: Doc, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    one = write(tmp_path, "a.json", a)
    assert main(["diff", one, write(tmp_path, "b.json", b)]) == 0
    assert "Differences: 0." in capsys.readouterr().out
    activity(b, "wk-01-task")["title"] = "Renamed"
    two = write(tmp_path, "b.json", b)
    for mode in ([], ["--check"]):
        assert main(["diff", one, two, *mode]) == 1
        out = capsys.readouterr().out
        assert "wk-01-task" in out and "Renamed" in out


def test_json_output_has_a_summary_and_hides_a_token(
    a: Doc, b: Doc, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    activity(b, "wk-01-guide")["media_refs"] = [
        "https://h.invalid/a.png?token=not-a-real-token"
    ]
    paths = write(tmp_path, "a.json", a), write(tmp_path, "b.json", b)
    assert main(["diff", *paths, "--json"]) == 1
    out = capsys.readouterr().out
    assert "not-a-real-token" not in out
    assert json.loads(out)["summary"] == {
        "differences": 1,
        "unmatched": 0,
        "not_compared": 0,
    }


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (None, "could not be read"),
        ("{secret-looking-value", "not JSON"),
        ('{"schema": "secret-looking-value"}', "not a valid course model"),
    ],
)
def test_a_file_that_cannot_be_compared_is_exit_2_without_its_content(
    a: Doc,
    text: str | None,
    expected: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    other = tmp_path / "b.json"
    if text is not None:
        other.write_text(text, encoding="utf-8")
    assert main(["diff", write(tmp_path, "a.json", a), str(other)]) == 2
    shown = capsys.readouterr()
    assert shown.out == "" and expected in shown.err
    assert "secret-looking-value" not in shown.err

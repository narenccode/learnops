"""The package-to-B2 builder (FR-C-01; checker design §3.3; decision 0003).

The golden test: the B1 example package builds exactly the hand-written B2 example
`from-package.json`. The other tests change one thing at a time.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from checker.builders import PackageInvalid, build_package_model
from contracts import DirectorySource, validate_course_model

REPO_ROOT = Path(__file__).resolve().parents[4]
PACKAGE = REPO_ROOT / "contracts" / "examples" / "course-package.v1"
MODEL = REPO_ROOT / "contracts" / "examples" / "course-model.v1" / "from-package.json"
ZONE = "Asia/Kolkata"
Doc = dict[str, Any]


def build(folder: Path, zone: str = ZONE) -> Doc:
    return build_package_model(DirectorySource(folder), zone).model


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """A writable copy of the B1 example package."""
    target = tmp_path / "pkg"
    shutil.copytree(PACKAGE, target)
    return target


def edit_course(folder: Path, change: Any) -> None:
    path = folder / "course.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")


def test_the_example_package_builds_the_example_model() -> None:
    expected = json.loads(MODEL.read_text(encoding="utf-8"))
    expected.pop("_note")
    assert build(PACKAGE) == expected


def test_the_built_model_is_valid_b2() -> None:
    assert validate_course_model(build(PACKAGE)).ok


def test_the_b8_2_sample_course_builds_a_valid_model() -> None:
    model = build(REPO_ROOT / "testdata" / "b8-2-sample-course" / "package")
    assert validate_course_model(model).ok
    assert [s["number"] for s in model["sections"]] == [
        4,
        5,
        6,
        7,
    ]  # numbered after the template's three sections


def test_cmids_are_synthetic_positive_and_in_document_order() -> None:
    model = build(PACKAGE)
    cmids = [a["cmid"] for s in model["sections"] for a in s["activities"]]
    assert cmids == [1, 2, 3, 4]


def test_the_timezone_decides_the_unlock_date(package: Path) -> None:
    kolkata = build(package)["sections"][1]["availability"]["c"][1]["t"]
    utc = build(package, "UTC")["sections"][1]["availability"]["c"][1]["t"]
    assert (kolkata, utc) == (1770575400, 1770595200)  # 2026-02-09 00:00 in each zone


def test_an_unknown_timezone_is_refused(package: Path) -> None:
    with pytest.raises(ValueError, match="SITE_TIMEZONE"):
        build(package, "Mars/olympus")


def test_unlock_after_only_and_start_date_only(package: Path) -> None:
    def change(doc: Doc) -> None:
        doc["sections"][1]["unlock"]["start_date"] = None

    edit_course(package, change)
    assert build(package)["sections"][1]["availability"] == {
        "op": "&",
        "c": [{"type": "completion", "cm": 2, "e": 1}],
        "showc": [True],
    }

    def date_only(doc: Doc) -> None:
        doc["sections"][0]["unlock"]["start_date"] = (
            "2026-02-09"  # first week: no `after`
        )

    edit_course(package, date_only)
    availability = build(package)["sections"][0]["availability"]
    assert availability["c"] == [{"type": "date", "d": ">=", "t": 1770575400}]
    assert availability["showc"] == [True]


def test_no_unlock_means_no_availability(package: Path) -> None:
    def change(doc: Doc) -> None:
        del doc["sections"][0]["unlock"]  # absent equals after null and start_date null

    edit_course(package, change)
    assert build(package)["sections"][0]["availability"] is None


def test_total_points_default_to_100_and_a_declared_value_is_copied(
    package: Path,
) -> None:
    def declared(doc: Doc) -> None:
        doc["course"]["total_points"] = 120

    edit_course(package, declared)
    assert build(package)["course"]["total_points"] == 120

    def absent(doc: Doc) -> None:
        del doc["course"]["total_points"]

    edit_course(package, absent)
    assert build(package)["course"]["total_points"] == 100


def test_the_grade_item_follows_the_points_and_practice_has_none(package: Path) -> None:
    model = build(package)
    pages = [
        a for s in model["sections"] for a in s["activities"] if a["type"] == "page"
    ]
    assert all(a["grade_item"] is None for a in pages)
    task = model["sections"][0]["activities"][1]
    assert task["grade_item"] == {"max_grade": 50}
    assert task["completion"] == {"tracking": "automatic", "submit": True}
    assert (
        task["marking_workflow"] is None
    )  # decision 0003 #16: stays null for a package


def test_the_h5p_practice_example(tmp_path: Path) -> None:
    folder = tmp_path / "h5p"
    shutil.copytree(PACKAGE / "h5p-practice", folder / "h5p-practice")
    shutil.copy(PACKAGE / "h5p-practice.yaml", folder / "course.yaml")
    (folder / "h5p-practice" / "wk-01-practice.h5p").write_bytes(b"synthetic")
    practice = build(folder)["sections"][0]["activities"][1]
    assert practice["type"] == "h5p"
    assert practice["grade_item"] is None
    assert practice["completion"] == {"tracking": "none"}


def test_the_marking_table_is_read_from_the_body(package: Path) -> None:
    body = package / "weeks" / "01-task.md"
    body.write_text("# Task\n\nNo table here.\n", encoding="utf-8")
    assert build(package)["sections"][0]["activities"][1]["marking_table"] == {
        "present": False,
        "points_total": None,
    }
    text = body.read_text(encoding="utf-8")
    body.write_text(
        text + "<!-- marking-table v1 -->\nnot a table\n<!-- /marking-table -->\n",
        encoding="utf-8",
    )
    # present but unreadable: present is true, the total is unknown (CK-09 reports it)
    assert build(package)["sections"][0]["activities"][1]["marking_table"] == {
        "present": True,
        "points_total": None,
    }


def test_media_refs_come_from_the_body_with_the_shared_extractor(package: Path) -> None:
    body = package / "weeks" / "01-guide.md"
    body.write_text(
        "See ![diagram](https://example.invalid/diagram.png) and ![x](media/x.png).\n",
        encoding="utf-8",
    )
    activity = build(package)["sections"][0]["activities"][0]
    assert activity["media_refs"] == [
        "https://example.invalid/diagram.png",
        "media/x.png",
    ]


def test_the_planted_ck12_variant_lists_its_full_address() -> None:
    folder = (
        REPO_ROOT
        / "testdata"
        / "b8-3-planted-errors"
        / "ck-12-full-url-media"
        / "package"
    )
    refs = [
        ref
        for section in build(folder)["sections"]
        for activity in section["activities"]
        for ref in activity["media_refs"]
    ]
    assert "https://example.invalid/diagram.png" in refs


def test_a_package_that_fails_b1_builds_no_model(package: Path) -> None:
    (package / "weeks" / "01-guide.md").unlink()
    with pytest.raises(PackageInvalid) as refused:
        build(package)
    assert refused.value.report.errors


def test_a_missing_course_yaml_builds_no_model(tmp_path: Path) -> None:
    with pytest.raises(PackageInvalid):
        build(tmp_path)


def test_sections_only_keeps_its_mode_and_a_reference_outside_the_package_is_reported(
    package: Path,
) -> None:
    def change(doc: Doc) -> None:
        doc["course"]["mode"] = "sections-only"
        doc["sections"] = doc["sections"][1:]
        doc["sections"][0]["number"] = 5
        doc["sections"][0]["unlock"]["after"] = "template-task"

    edit_course(package, change)
    built = build_package_model(DirectorySource(package), ZONE)
    assert built.model["source"]["mode"] == "sections-only"
    availability = built.model["sections"][0]["availability"]
    assert [c["type"] for c in availability["c"]] == [
        "date"
    ]  # no condition is invented
    assert built.unresolved == ("template-task",)


def test_the_builder_does_not_change_the_package(package: Path) -> None:
    before = {p: p.read_bytes() for p in package.rglob("*") if p.is_file()}
    build(package)
    assert {p: p.read_bytes() for p in package.rglob("*") if p.is_file()} == before


def test_the_builder_does_not_change_its_output_between_runs() -> None:
    assert build(PACKAGE) == copy.deepcopy(build(PACKAGE))


def first_body(folder: Path, kind: str) -> Path:
    doc = yaml.safe_load((folder / "course.yaml").read_text(encoding="utf-8"))
    activities = (a for s in doc["sections"] for a in s["activities"])
    return folder / next(a["body"] for a in activities if a["type"] == kind)


@pytest.mark.parametrize("encoding", ["cp1252", "utf-16", "utf-16-le"])
def test_a_body_that_is_not_utf8_is_refused_by_name(
    package: Path, encoding: str
) -> None:
    body = first_body(package, "assignment")
    body.write_bytes("A caf\u00e9 task.".encode(encoding))
    with pytest.raises(PackageInvalid) as caught:
        build(package)
    assert body.relative_to(package).as_posix() in str(caught.value)
    assert [issue.code for issue in caught.value.report.errors] == ["body_not_utf8"]


def test_a_byte_order_mark_does_not_hide_the_marking_table(package: Path) -> None:
    body = first_body(package, "assignment")
    text = body.read_text(encoding="utf-8")
    table = text[text.index("<!-- marking-table") :]
    body.write_text(table, encoding="utf-8-sig")
    tables = [
        a["marking_table"]
        for s in build(package)["sections"]
        for a in s["activities"]
        if a["type"] == "assignment"
    ]
    assert all(t["present"] and t["points_total"] is not None for t in tables)


def test_whole_numbers_written_with_a_decimal_point_become_integers(
    package: Path,
) -> None:
    def change(doc: Doc) -> None:
        doc["course"]["total_points"] = 100.0
        for section in doc["sections"]:
            section["number"] = float(section["number"])
            for activity in section["activities"]:
                if "points" in activity:
                    activity["points"] = float(activity["points"])

    edit_course(package, change)
    model = build(package)
    numbers = [model["course"]["total_points"]]
    numbers += [s["number"] for s in model["sections"]]
    numbers += [
        a["grade_item"]["max_grade"]
        for s in model["sections"]
        for a in s["activities"]
        if a["grade_item"]
    ]
    assert all(type(n) is int for n in numbers)

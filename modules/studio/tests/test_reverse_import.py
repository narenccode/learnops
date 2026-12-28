"""FR-S-08: reverse import, a Moodle backup (`.mbz`) back to a course package (PRD C1.7, B1, B1.4).

The library reads a backup and gives the files of a B1 package and a report. Nothing is dropped
silently: what cannot be brought in is listed, a protected item is left out and named, and what the
shared validator finds in the result is part of the report. These tests build backups with the
Studio writer (that is the round trip of module rule 8, as far as a library can show it) and change
them by hand to show what a real Moodle export holds that Studio does not write. That a real
Moodle 5.3 export reads the same way is shown only in the lab. Test data only.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import tarfile
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from contracts import ValidationConfig, read_marking_table
from contracts.schema import load_schema
from studio.backup import build_mbz
from studio.backup.archive import write_mbz
from studio.backup.course_model import read_course
from studio.backup.files import course_files
from studio.page_html import render_page
from studio.reverse import (
    DEFAULT_MAX_ENTRIES,
    DEFAULT_MAX_UNPACKED_BYTES,
    DEFAULT_PROTECTED,
    ImportResult,
    Limits,
    ReverseRefused,
    import_mbz,
)
from studio.reverse import archive as archive_module

PACKAGE = (
    Path(__file__).resolve().parents[3] / "testdata" / "b8-2-sample-course" / "package"
)
NOW = 1_797_055_097
NULL = "$@NULL@$"
SENTINEL = "someone-private@example.invalid"  # a stand-in for learner data in a backup


# --- helpers -----------------------------------------------------------------------------------


def base_files() -> dict[str, bytes]:
    """The files of the B8.2 sample as the Studio writer makes them, before the archive."""
    return course_files(read_course(PACKAGE, timezone="UTC"), NOW)


def write(files: dict[str, bytes], folder: Path, name: str = "backup.mbz") -> Path:
    path = folder / name
    path.write_bytes(write_mbz(files, now=NOW))
    return path


def edit_xml(
    files: dict[str, bytes], name: str, change: Callable[[ET.Element], None]
) -> None:
    root = ET.fromstring(files[name])
    change(root)
    files[name] = ET.tostring(root, encoding="utf-8")


def set_text(root: ET.Element, path: str, value: str | None) -> None:
    found = root.find(path)
    assert found is not None, path
    found.text = NULL if value is None else value


def folder_of(files: dict[str, bytes], tag: str, cmid: int) -> str:
    return f"activities/{tag}_{cmid}"


def add_activity(
    files: dict[str, bytes],
    kind: str,
    cmid: int,
    *,
    section_id: int,
    title: str,
    idnumber: str | None,
    content: str | None = "<p>Text.</p>",
    visible: int = 1,
) -> None:
    """Add a module of any kind to a backup the way Moodle lists one: the backup index, the
    section's sequence and a `module.xml`, plus a small content file for page and label."""
    directory = f"activities/{kind}_{cmid}"
    module = ET.Element("module", id=str(cmid), version="2026100500")
    for tag, value in (
        ("modulename", kind),
        ("sectionid", str(section_id)),
        ("idnumber", NULL if idnumber is None else idnumber),
        ("visible", str(visible)),
        ("completion", "0"),
        ("availability", NULL),
    ):
        ET.SubElement(module, tag).text = value
    files[f"{directory}/module.xml"] = ET.tostring(module, encoding="utf-8")
    if kind in ("page", "label"):
        outer = ET.Element("activity", id=str(cmid), modulename=kind)
        inner = ET.SubElement(outer, kind, id=str(cmid))
        ET.SubElement(inner, "name").text = title
        ET.SubElement(inner, "content" if kind == "page" else "intro").text = content
        files[f"{directory}/{kind}.xml"] = ET.tostring(outer, encoding="utf-8")
    if kind == "assign":
        outer = ET.Element("activity", id=str(cmid), modulename=kind)
        inner = ET.SubElement(outer, "assign", id=str(cmid))
        ET.SubElement(inner, "name").text = title
        ET.SubElement(inner, "intro").text = content
        ET.SubElement(inner, "grade").text = "10.00000"
        ET.SubElement(inner, "completionsubmit").text = "1"
        files[f"{directory}/assign.xml"] = ET.tostring(outer, encoding="utf-8")

    def index(root: ET.Element) -> None:
        listing = root.find("information/contents/activities")
        assert listing is not None
        entry = ET.SubElement(listing, "activity")
        for tag, value in (
            ("moduleid", str(cmid)),
            ("sectionid", str(section_id)),
            ("modulename", kind),
            ("title", title),
            ("directory", directory),
        ):
            ET.SubElement(entry, tag).text = value

    edit_xml(files, "moodle_backup.xml", index)

    def sequence(root: ET.Element) -> None:
        found = root.find("sequence")
        assert found is not None
        found.text = f"{found.text},{cmid}" if found.text else str(cmid)

    edit_xml(files, f"sections/section_{section_id}/section.xml", sequence)


def body(result: ImportResult, idnumber: str) -> str:
    document = yaml.safe_load(result.files["course.yaml"])
    for section in document["sections"]:
        for activity in section["activities"]:
            if activity["idnumber"] == idnumber:
                return result.files[activity["body"]]
    raise AssertionError(idnumber)


def idnumbers(result: ImportResult) -> list[str]:
    document = yaml.safe_load(result.files["course.yaml"])
    return [a["idnumber"] for s in document["sections"] for a in s["activities"]]


def shape(document: dict[str, Any]) -> list[Any]:
    return [
        (
            s["number"],
            s["title"],
            (s.get("unlock") or {}).get("after"),
            [
                (
                    a["type"],
                    a["idnumber"],
                    a["title"],
                    a.get("points"),
                    a.get("submission"),
                    a.get("completion"),
                )
                for a in s["activities"]
            ],
        )
        for s in document["sections"]
    ]


def kinds(result: ImportResult, kind: str) -> list[str]:
    return [item.place + " " + item.message for item in result.report.of(kind)]


@pytest.fixture
def built(tmp_path: Path) -> Path:
    return write(base_files(), tmp_path)


# --- the round trip -----------------------------------------------------------------------------


def test_a_built_package_comes_back_with_the_same_structure(tmp_path: Path) -> None:
    result = import_mbz(_mbz(tmp_path, build_mbz(PACKAGE, now=NOW)))
    original = yaml.safe_load((PACKAGE / "course.yaml").read_text(encoding="utf-8"))
    got = yaml.safe_load(result.files["course.yaml"])
    assert shape(got) == shape(original)
    for key in ("shortname", "fullname", "total_points", "mode"):
        assert got["course"][key] == original["course"][key]
    # Moodle stores no idnumber for a section (B1.2): the number is kept and the label is left out.
    assert all("idnumber" not in section for section in got["sections"])
    assert got["schema"] == "learnops.course/v1"
    assert result.ok


def _mbz(folder: Path, data: bytes) -> Path:
    path = folder / "built.mbz"
    path.write_bytes(data)
    return path


def test_the_slug_is_made_from_the_short_name_and_said_so(built: Path) -> None:
    result = import_mbz(built)
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["course"]["slug"] == "sample-doc-101"
    assert any("slug" in text for text in kinds(result, "warning"))


def test_the_imported_package_rebuilds_and_reads_back_the_same(
    built: Path, tmp_path: Path
) -> None:
    """Import, build from the result, import again: nothing changes (module rule 8, in the library)."""
    first = import_mbz(built)
    assert first.ok
    folder = tmp_path / "again"
    for name, text in first.files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    second = import_mbz(_mbz(tmp_path, build_mbz(folder, now=NOW)))
    assert second.files == first.files


def test_marking_tables_come_back_as_markdown_tables_that_read_the_same(
    built: Path,
) -> None:
    result = import_mbz(built)
    for week in ("01", "02", "03", "04"):
        original = read_marking_table(
            (PACKAGE / "weeks" / f"{week}-task.md").read_text(encoding="utf-8")
        )
        got = read_marking_table(body(result, f"wk-{week}-task"))
        assert original.kind == "table"
        assert got.criteria == original.criteria
        assert got.points_total == original.points_total


def test_a_page_keeps_its_html_and_renders_the_same(built: Path) -> None:
    result = import_mbz(built)
    archive = ET.fromstring(base_files()["activities/page_100/page.xml"])
    original = archive.findtext("page/content")
    assert original
    rendered = render_page(body(result, "wk-01-guide")).html
    squeeze = lambda text: re.sub(r"\s+", " ", re.sub(r">\s+<", "><", text)).strip()  # noqa: E731
    assert squeeze(rendered) == squeeze(original)


def test_the_same_backup_gives_the_same_files_every_time(built: Path) -> None:
    assert import_mbz(built).files == import_mbz(built).files


# --- unlock rules ---------------------------------------------------------------------------------


def set_availability(files: dict[str, bytes], section_id: int, value: object) -> None:
    text = None if value is None else json.dumps(value, separators=(",", ":"))
    edit_xml(
        files,
        f"sections/section_{section_id}/section.xml",
        lambda root: set_text(root, "availabilityjson", text),
    )


def timestamp(day: str, hour: int = 0, zone: Any = UTC) -> int:
    year, month, date = (int(part) for part in day.split("-"))
    return int(datetime(year, month, date, hour, tzinfo=zone).timestamp())


def test_a_start_date_comes_back_as_a_date_in_the_chosen_time_zone(
    tmp_path: Path,
) -> None:
    files = base_files()
    set_availability(
        files,
        11,
        {"op": "&", "c": [{"type": "date", "d": ">=", "t": timestamp("2026-12-21")}]},
    )
    result = import_mbz(write(files, tmp_path))
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["sections"][0]["unlock"]["start_date"] == "2026-12-21"
    assert document["sections"][0]["unlock"]["after"] is None
    assert not kinds(result, "warning") or all(
        "start" not in text for text in kinds(result, "warning")
    )


def test_a_start_time_that_is_not_midnight_says_the_time_of_day_is_dropped(
    tmp_path: Path,
) -> None:
    files = base_files()
    set_availability(
        files,
        11,
        {
            "op": "&",
            "c": [{"type": "date", "d": ">=", "t": timestamp("2026-12-21", 9)}],
        },
    )
    result = import_mbz(write(files, tmp_path))
    assert any("time of day" in text for text in kinds(result, "warning"))


@pytest.mark.parametrize(
    "rule",
    [
        {"op": "|", "c": [{"type": "completion", "cm": 101, "e": 1}]},
        {"op": "&", "c": [{"type": "grade", "id": 5, "min": 50}]},
        {"op": "&", "c": [{"type": "date", "d": "<", "t": 1}]},
        {"op": "&", "c": [{"type": "completion", "cm": 101, "e": 2}]},
        {
            "op": "&",
            "c": [
                {"type": "completion", "cm": 101, "e": 1},
                {"type": "completion", "cm": 100, "e": 1},
            ],
        },
        {"op": "&", "c": [{"op": "|", "c": []}]},
        "not json at all",
    ],
)
def test_an_unlock_rule_that_b1_cannot_say_is_reported_and_the_section_is_left_open(
    tmp_path: Path, rule: object
) -> None:
    """A rule that is not understood is never guessed at, and never silently dropped."""
    files = base_files()
    edit_xml(
        files,
        "sections/section_12/section.xml",
        lambda root: set_text(
            root,
            "availabilityjson",
            rule if isinstance(rule, str) else json.dumps(rule),
        ),
    )
    result = import_mbz(write(files, tmp_path))
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["sections"][1]["unlock"]["after"] is None
    assert any("unlock" in text for text in kinds(result, "warning"))


def test_a_section_that_waits_for_a_left_out_item_is_reported(tmp_path: Path) -> None:
    files = base_files()
    # Week 2 waits for the week 1 task (cmid 101). Make that task a protected item.
    edit_xml(
        files,
        "activities/assign_101/module.xml",
        lambda root: set_text(root, "idnumber", "final-project"),
    )
    result = import_mbz(write(files, tmp_path))
    assert "wk-01-task" not in idnumbers(result)
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["sections"][1]["unlock"]["after"] is None
    assert any("unlock" in text for text in kinds(result, "warning"))


# --- what is not brought in --------------------------------------------------------------------


def test_an_item_of_a_kind_studio_does_not_make_is_reported_and_left_out(
    tmp_path: Path,
) -> None:
    files = base_files()
    add_activity(
        files,
        "quiz",
        150,
        section_id=11,
        title="A quiz",
        idnumber="quiz-1",
        content=None,
    )
    add_activity(
        files, "forum", 151, section_id=12, title="A forum", idnumber=None, content=None
    )
    result = import_mbz(write(files, tmp_path))
    listed = kinds(result, "not_imported")
    assert any("quiz" in text and "A quiz" in text for text in listed)
    assert any("forum" in text and "A forum" in text for text in listed)
    assert "quiz-1" not in idnumbers(result)
    assert len(idnumbers(result)) == 8  # the eight Studio items are all there
    assert result.ok  # a skipped kind does not make the package invalid


def test_a_web_link_is_reported_because_b1_has_no_place_for_its_address(
    tmp_path: Path,
) -> None:
    files = base_files()
    add_activity(
        files,
        "url",
        152,
        section_id=11,
        title="A link",
        idnumber="link-1",
        content=None,
    )
    result = import_mbz(write(files, tmp_path))
    assert any("address" in text for text in kinds(result, "not_imported"))
    assert "link-1" not in idnumbers(result)


def test_the_two_protected_items_are_left_out_and_named(tmp_path: Path) -> None:
    files = base_files()
    add_activity(
        files,
        "assign",
        160,
        section_id=13,
        title="Final project",
        idnumber="final-project",
    )
    add_activity(
        files,
        "feedback",
        161,
        section_id=13,
        title="Course feedback",
        idnumber="course-feedback",
    )
    result = import_mbz(write(files, tmp_path))
    protected = kinds(result, "protected")
    assert any("final-project" in text for text in protected)
    assert any("course-feedback" in text for text in protected)
    assert not {"final-project", "course-feedback"} & set(idnumbers(result))
    blob = "".join(result.files.values())
    assert "final-project" not in blob and "course-feedback" not in blob


def test_an_idnumber_a_site_protects_is_left_out_too(tmp_path: Path) -> None:
    files = base_files()
    add_activity(
        files, "page", 162, section_id=11, title="Site page", idnumber="site-only"
    )
    plain = import_mbz(write(files, tmp_path))
    assert "site-only" in idnumbers(plain)
    guarded = import_mbz(
        write(files, tmp_path, "again.mbz"),
        config=ValidationConfig(protected_idnumbers=["site-only"]),
    )
    assert "site-only" not in idnumbers(guarded)
    assert any("site-only" in text for text in kinds(guarded, "protected"))


def test_the_protected_defaults_are_the_ones_the_schema_rejects() -> None:
    """The defaults live in the schema only; this keeps the copy here from drifting."""
    schema = load_schema()
    rejected = schema["$defs"]["idnumber"]["allOf"][1]["not"]["enum"]
    assert sorted(DEFAULT_PROTECTED) == sorted(rejected)


def test_an_item_without_an_idnumber_b1_accepts_is_reported(tmp_path: Path) -> None:
    files = base_files()
    add_activity(files, "page", 170, section_id=11, title="No label", idnumber=None)
    add_activity(
        files, "page", 171, section_id=11, title="Bad label", idnumber="Not Valid!"
    )
    result = import_mbz(write(files, tmp_path))
    listed = kinds(result, "not_imported")
    assert any("No label" in text and "idnumber" in text for text in listed)
    assert any("Bad label" in text and "idnumber" in text for text in listed)


def test_an_idnumber_used_twice_is_imported_once(tmp_path: Path) -> None:
    files = base_files()
    add_activity(
        files, "page", 172, section_id=11, title="Again", idnumber="wk-01-guide"
    )
    result = import_mbz(write(files, tmp_path))
    assert idnumbers(result).count("wk-01-guide") == 1
    assert any("wk-01-guide" in text for text in kinds(result, "not_imported"))


def test_items_in_the_general_section_are_reported(tmp_path: Path) -> None:
    files = base_files()
    add_activity(files, "page", 173, section_id=10, title="Welcome", idnumber="welcome")
    result = import_mbz(write(files, tmp_path))
    assert "welcome" not in idnumbers(result)
    assert any("Welcome" in text for text in kinds(result, "not_imported"))


def test_a_section_with_nothing_to_bring_in_is_reported_and_left_out(
    tmp_path: Path,
) -> None:
    files = base_files()
    for cmid, tag in ((106, "page"), (107, "assign")):
        edit_xml(
            files,
            f"activities/{tag}_{cmid}/module.xml",
            lambda root: set_text(root, "idnumber", "course-feedback"),
        )
    result = import_mbz(write(files, tmp_path))
    document = yaml.safe_load(result.files["course.yaml"])
    assert [s["number"] for s in document["sections"]] == [4, 5, 6]
    assert any("section 7" in text for text in kinds(result, "not_imported"))


def test_media_files_are_not_brought_in_and_the_page_says_so(tmp_path: Path) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/page_100/page.xml",
        lambda root: set_text(
            root,
            "page/content",
            '<p>See <img src="@@PLUGINFILE@@/picture.png" alt="a picture"></p>',
        ),
    )
    result = import_mbz(write(files, tmp_path))
    assert any(
        "wk-01-guide" in text and "files" in text for text in kinds(result, "warning")
    )


def test_hidden_items_and_sections_are_reported(tmp_path: Path) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/page_100/module.xml",
        lambda root: set_text(root, "visible", "0"),
    )
    edit_xml(
        files,
        "sections/section_14/section.xml",
        lambda root: set_text(root, "visible", "0"),
    )
    result = import_mbz(write(files, tmp_path))
    warnings = kinds(result, "warning")
    assert any("wk-01-guide" in text and "hidden" in text for text in warnings)
    assert any("section 7" in text and "hidden" in text for text in warnings)


def test_what_the_build_cleaning_would_take_out_is_listed(tmp_path: Path) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/page_100/page.xml",
        lambda root: set_text(
            root,
            "page/content",
            "<p>Hi</p><script>alert(1)</script><iframe src='x'></iframe>",
        ),
    )
    result = import_mbz(write(files, tmp_path))
    assert any(
        "wk-01-guide" in text and "script" in text for text in kinds(result, "warning")
    )


def test_text_that_does_not_read_back_the_same_is_reported(tmp_path: Path) -> None:
    """Markdown would read the stars of this text as emphasis, so it is not what Moodle showed."""
    files = base_files()
    edit_xml(
        files,
        "activities/page_100/page.xml",
        lambda root: set_text(root, "page/content", "see *this* and <b>that</b>"),
    )
    result = import_mbz(write(files, tmp_path))
    assert any(
        "wk-01-guide" in text and "preview" in text for text in kinds(result, "warning")
    )


# --- assignments and their tables ---------------------------------------------------------------


def test_an_assignment_without_completion_on_submit_is_reported_because_b1_has_one_value(
    tmp_path: Path,
) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/assign_101/assign.xml",
        lambda root: set_text(root, "assign/completionsubmit", "0"),
    )
    result = import_mbz(write(files, tmp_path))
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["sections"][0]["activities"][1]["completion"] == "submit"
    assert any(
        "wk-01-task" in text and "complete" in text for text in kinds(result, "warning")
    )


def test_an_assignment_that_takes_no_submission_makes_the_package_invalid_and_says_so(
    tmp_path: Path,
) -> None:
    files = base_files()

    def disable(root: ET.Element) -> None:
        for row in root.iter("plugin_config"):
            if (
                row.findtext("subtype") == "assignsubmission"
                and row.findtext("name") == "enabled"
            ):
                set_text(row, "value", "0")

    edit_xml(files, "activities/assign_101/assign.xml", disable)
    result = import_mbz(write(files, tmp_path))
    assert not result.ok
    assert any("wk-01-task" in text for text in kinds(result, "problem"))


def test_an_assignment_without_a_marking_table_is_a_problem_of_the_package(
    tmp_path: Path,
) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/assign_101/assign.xml",
        lambda root: set_text(root, "assign/intro", "<p>No table here.</p>"),
    )
    result = import_mbz(write(files, tmp_path))
    assert not result.ok
    assert any(
        "wk-01-task" in text and "table" in text for text in kinds(result, "problem")
    )


def test_a_table_whose_points_do_not_add_up_is_a_problem_of_the_package(
    tmp_path: Path,
) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/assign_101/assign.xml",
        lambda root: set_text(root, "assign/grade", "30.00000"),
    )
    result = import_mbz(write(files, tmp_path))
    assert not result.ok
    assert any("wk-01-task" in text for text in kinds(result, "problem"))


def test_a_grade_that_is_not_a_whole_number_of_points_is_reported(
    tmp_path: Path,
) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/assign_101/assign.xml",
        lambda root: set_text(root, "assign/grade", "-1.00000"),  # a scale
    )
    result = import_mbz(write(files, tmp_path))
    assert not result.ok
    assert any(
        "wk-01-task" in text and "points" in text for text in kinds(result, "problem")
    )


def test_a_table_the_markdown_reader_would_change_stays_html_and_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last check before a table is written: Markdown must read back as the same table."""
    from studio.reverse import importer

    class Different:
        criteria: tuple[()] = ()

    monkeypatch.setattr(importer, "read_marking_table", lambda text: Different())
    result = import_mbz(_mbz(tmp_path, build_mbz(PACKAGE, now=NOW)))
    assert not result.ok
    assert any("wk-01-task" in text for text in kinds(result, "problem"))
    assert "| Criterion" not in body(result, "wk-01-task")


def test_a_table_cell_with_a_bar_cannot_be_written_and_is_reported(
    tmp_path: Path,
) -> None:
    files = base_files()

    def change(root: ET.Element) -> None:
        intro = root.find("assign/intro")
        assert intro is not None and intro.text
        intro.text = intro.text.replace("Working demo", "Demo | and more", 1)

    edit_xml(files, "activities/assign_101/assign.xml", change)
    result = import_mbz(write(files, tmp_path))
    assert any(
        "wk-01-task" in text and "|" in text for text in kinds(result, "problem")
    )


def test_the_course_total_is_read_from_the_gradebook(tmp_path: Path) -> None:
    files = base_files()

    def change(root: ET.Element) -> None:
        for item in root.iter("grade_item"):
            if item.findtext("itemtype") == "course":
                set_text(item, "grademax", "120.00000")

    edit_xml(files, "gradebook.xml", change)
    result = import_mbz(write(files, tmp_path))
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["course"]["total_points"] == 120
    assert not result.ok  # B1.2 rule 3: 100 points are given out, 120 are claimed
    assert any("120" in text or "total" in text for text in kinds(result, "problem"))


# --- time zone, privacy -----------------------------------------------------------------------


def test_an_unknown_time_zone_refuses_before_anything_is_read(built: Path) -> None:
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(built, timezone="Mars/Olympus")
    assert "Mars/Olympus" in caught.value.message


def test_learner_data_in_a_backup_is_never_read_or_copied(tmp_path: Path) -> None:
    files = base_files()
    files["users.xml"] = (
        f"<users><user><email>{SENTINEL}</email></user></users>".encode()
    )
    files["course/enrolments.xml"] = files["course/enrolments.xml"] + SENTINEL.encode()
    result = import_mbz(write(files, tmp_path))
    everything = "".join(result.files.values()) + repr(result.report)
    assert SENTINEL not in everything


# --- refusals -----------------------------------------------------------------------------------


def tar_of(
    members: list[tuple[str, bytes] | tarfile.TarInfo], path: Path, *, gz: bool = True
) -> Path:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for member in members:
            if isinstance(member, tarfile.TarInfo):
                tar.addfile(member)
            else:
                info = tarfile.TarInfo(member[0])
                info.size = len(member[1])
                tar.addfile(info, io.BytesIO(member[1]))
    path.write_bytes(gzip.compress(buffer.getvalue()) if gz else buffer.getvalue())
    return path


def link(name: str, kind: bytes) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = "/etc/passwd"
    return info


@pytest.mark.parametrize(
    "name",
    ["../evil.xml", "/etc/evil.xml", "a/../../evil.xml", "a\\evil.xml", "x/./y.xml"],
)
def test_an_unsafe_member_name_refuses_the_whole_backup(
    tmp_path: Path, name: str
) -> None:
    path = tar_of([("moodle_backup.xml", b"<a/>"), (name, b"<a/>")], tmp_path / "b.mbz")
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path)
    # the entry is the reason, not the missing course files that would also refuse this backup
    assert "not allowed" in caught.value.message
    assert "b.mbz" in caught.value.message


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE])
def test_a_link_or_special_member_refuses_the_whole_backup(
    tmp_path: Path, kind: bytes
) -> None:
    path = tar_of(
        [("moodle_backup.xml", b"<a/>"), link("course/x.xml", kind)], tmp_path / "b.mbz"
    )
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path)
    assert "not allowed" in caught.value.message


def test_the_same_member_twice_refuses_the_backup(tmp_path: Path) -> None:
    path = tar_of(
        [("moodle_backup.xml", b"<a/>"), ("moodle_backup.xml", b"<b/>")],
        tmp_path / "b.mbz",
    )
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path)
    assert "twice" in caught.value.message


def test_more_entries_than_the_limit_refuses_the_backup(tmp_path: Path) -> None:
    path = tar_of([(f"f{i}.xml", b"<a/>") for i in range(6)], tmp_path / "b.mbz")
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path, limits=Limits(max_entries=5))
    assert "5" in caught.value.message


def test_a_backup_that_unpacks_to_more_than_the_limit_is_refused_while_reading(
    tmp_path: Path,
) -> None:
    """A few kilobytes of zeros unpack to megabytes: the limit counts what comes out, not the file."""
    path = tar_of([("big.bin", bytes(5 * 1024 * 1024))], tmp_path / "b.mbz")
    assert path.stat().st_size < 50_000
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path, limits=Limits(max_unpacked_bytes=1024 * 1024, max_entries=10))
    assert "more than 1 MB" in caught.value.message
    assert "b.mbz" in caught.value.message


def test_one_xml_file_over_the_limit_refuses_the_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(archive_module, "MAX_XML_BYTES", 100)
    path = write(base_files(), tmp_path)
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path)
    assert ".xml" in caught.value.message


@pytest.mark.parametrize("content", [b"", b"not a backup at all", bytes(range(256))])
def test_a_file_that_is_not_gzip_is_refused_with_what_to_do(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "plain.mbz"
    path.write_bytes(content)
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path)
    assert "plain.mbz" in caught.value.message


def test_a_tar_that_is_not_compressed_is_refused(tmp_path: Path) -> None:
    path = tar_of([("moodle_backup.xml", b"<a/>")], tmp_path / "b.mbz", gz=False)
    with pytest.raises(ReverseRefused):
        import_mbz(path)


def test_a_damaged_archive_is_refused(tmp_path: Path) -> None:
    good = write(base_files(), tmp_path).read_bytes()
    path = tmp_path / "cut.mbz"
    path.write_bytes(good[: len(good) // 2])
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(path)
    assert "cut.mbz" in caught.value.message


def test_a_file_that_does_not_exist_or_is_a_folder_is_refused(tmp_path: Path) -> None:
    for path in (tmp_path / "missing.mbz", tmp_path):
        with pytest.raises(ReverseRefused) as caught:
            import_mbz(path)
        assert path.name in caught.value.message


@pytest.mark.parametrize(
    "missing",
    [
        "moodle_backup.xml",
        "course/course.xml",
        "sections/section_11/section.xml",
        "activities/page_100/module.xml",
        "activities/page_100/page.xml",
        "activities/assign_101/assign.xml",
    ],
)
def test_a_backup_missing_a_file_it_needs_names_that_file(
    tmp_path: Path, missing: str
) -> None:
    files = base_files()
    del files[missing]
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(write(files, tmp_path))
    assert missing in caught.value.message


@pytest.mark.parametrize(
    "broken",
    [
        "moodle_backup.xml",
        "course/course.xml",
        "sections/section_11/section.xml",
        "activities/page_100/page.xml",
    ],
)
def test_a_file_that_is_not_xml_is_named(tmp_path: Path, broken: str) -> None:
    files = base_files()
    files[broken] = b"<broken><oops"
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(write(files, tmp_path))
    assert broken in caught.value.message


def test_a_course_without_a_name_is_refused(tmp_path: Path) -> None:
    files = base_files()
    edit_xml(files, "course/course.xml", lambda root: set_text(root, "shortname", None))
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(write(files, tmp_path))
    assert "shortname" in caught.value.message


def test_a_backup_with_no_sections_to_bring_in_is_refused(tmp_path: Path) -> None:
    files = base_files()

    def everything_is_a_forum(root: ET.Element) -> None:
        for name in root.iter("modulename"):
            name.text = "forum"

    edit_xml(files, "moodle_backup.xml", everything_is_a_forum)
    with pytest.raises(ReverseRefused) as caught:
        import_mbz(write(files, tmp_path))
    assert "nothing" in caught.value.message


def test_the_limits_have_stated_defaults() -> None:
    assert DEFAULT_MAX_UNPACKED_BYTES == 200 * 1024 * 1024
    assert DEFAULT_MAX_ENTRIES == 5000
    assert Limits() == Limits(DEFAULT_MAX_UNPACKED_BYTES, DEFAULT_MAX_ENTRIES)


# --- found on a real Moodle course (lab, 19 December 2026) ----------------------------------------


@pytest.mark.parametrize(
    "empty", ['{"op":"&","c":[],"showc":[]}', '{"op":"|","c":[],"show":true}']
)
def test_an_empty_restriction_is_no_restriction(tmp_path: Path, empty: str) -> None:
    """Moodle keeps an empty tree where a restriction was added and removed again."""
    files = base_files()
    edit_xml(
        files,
        "sections/section_11/section.xml",
        lambda root: set_text(root, "availabilityjson", empty),
    )
    edit_xml(
        files,
        "activities/page_100/module.xml",
        lambda root: set_text(root, "availability", empty),
    )
    result = import_mbz(write(files, tmp_path))
    assert not any("rule" in text for text in kinds(result, "warning"))


def test_non_breaking_spaces_do_not_count_as_a_difference(tmp_path: Path) -> None:
    files = base_files()
    edit_xml(
        files,
        "activities/page_100/page.xml",
        lambda root: set_text(
            root, "page/content", "<p>\xa0One guide page.\xa0 \xa0</p>"
        ),
    )
    result = import_mbz(write(files, tmp_path))
    assert not any("preview" in text for text in kinds(result, "warning"))


def test_the_points_of_a_left_out_protected_assignment_are_not_part_of_the_total(
    tmp_path: Path,
) -> None:
    """The gradebook total of a real course counts the final project, which the package leaves out."""
    files = base_files()
    add_activity(
        files,
        "assign",
        180,
        section_id=13,
        title="Final project",
        idnumber="final-project",
    )

    def change(root: ET.Element) -> None:
        for item in root.iter("grade_item"):
            if item.findtext("itemtype") == "course":
                set_text(
                    item, "grademax", "110.00000"
                )  # 100 of the weeks and 10 of the project

    edit_xml(files, "gradebook.xml", change)
    result = import_mbz(write(files, tmp_path))
    document = yaml.safe_load(result.files["course.yaml"])
    assert document["course"]["total_points"] == 100
    assert not any("total_points" in text for text in kinds(result, "problem"))


def test_a_section_that_was_empty_says_so(tmp_path: Path) -> None:
    files = base_files()
    edit_xml(
        files,
        "sections/section_14/section.xml",
        lambda root: set_text(root, "sequence", ""),
    )
    result = import_mbz(write(files, tmp_path))
    assert any(
        "section 7" in text and "empty" in text
        for text in kinds(result, "not_imported")
    )


def test_the_report_names_the_activity_and_the_rule_that_was_left_out(
    tmp_path: Path,
) -> None:
    """B1 has `unlock` on a section only, so an activity's own rule cannot be kept (review of #474)."""
    rule = '{"op":"&","c":[{"type":"date","d":">=","t":1797000000}],"showc":[true]}'
    files = base_files()
    edit_xml(
        files,
        "activities/page_100/module.xml",
        lambda root: set_text(root, "availability", rule),
    )
    result = import_mbz(write(files, tmp_path))
    (warning,) = [
        item for item in result.report.of("warning") if "access rule" in item.message
    ]
    assert "wk-01-guide" in warning.place
    assert rule in warning.message

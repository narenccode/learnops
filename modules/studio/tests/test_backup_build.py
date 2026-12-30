"""The `.mbz` writer (FR-S-06; PRD C1.5, C1.8; decision 0028, the Moodle 5.3 backup format).

The expected shapes come from decision 0028, which records what a real Moodle 5.3 backup holds.
That a file restores is proved only by the harness (design row 16), never by these tests.
"""

import gzip
import io
import json
import re
import shutil
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from studio.backup import BuildRefused, build_mbz

PACKAGE = (
    Path(__file__).resolve().parents[3] / "testdata" / "b8-2-sample-course" / "package"
)
NOW = 1_797_055_097  # a fixed time: the same package must give the same bytes
NULL = "$@NULL@$"

ALWAYS_PRESENT = {
    "moodle_backup.xml",
    "completion.xml",
    "files.xml",
    "grade_history.xml",
    "gradebook.xml",
    "groups.xml",
    "outcomes.xml",
    "questions.xml",
    "roles.xml",
    "scales.xml",
    "course/course.xml",
    "course/enrolments.xml",
    "course/roles.xml",
    "course/inforef.xml",
    "course/completiondefaults.xml",
    "course/contentbank.xml",
}
MODULE_XML_ORDER = [
    "modulename",
    "sectionid",
    "sectionnumber",
    "idnumber",
    "added",
    "score",
    "indent",
    "visible",
    "visibleoncoursepage",
    "visibleold",
    "groupmode",
    "groupingid",
    "completion",
    "completiongradeitemnumber",
    "completionpassgrade",
    "completionview",
    "completionexpected",
    "availability",
    "showdescription",
    "downloadcontent",
    "lang",
    "enableaitools",
    "enabledaiactions",
    "tags",
]


def read_mbz(data: bytes) -> tuple[list[tarfile.TarInfo], dict[str, bytes]]:
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        members = tar.getmembers()
        files = {
            m.name: extracted.read()
            for m in members
            if m.isfile() and (extracted := tar.extractfile(m)) is not None
        }
    return members, files


def xml(files: dict[str, bytes], name: str) -> ET.Element:
    return ET.fromstring(files[name])


def make_package(tmp_path: Path, edit: object = None) -> Path:
    """A copy of B8.2 whose course.yaml `edit` may change before it is written."""
    root = tmp_path / "package"
    shutil.copytree(PACKAGE, root)
    if edit is not None:
        document = yaml.safe_load((root / "course.yaml").read_text(encoding="utf-8"))
        edit(document)  # type: ignore[operator]
        (root / "course.yaml").write_text(
            yaml.safe_dump(document, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
    return root


@pytest.fixture(scope="module")
def built() -> tuple[list[tarfile.TarInfo], dict[str, bytes]]:
    return read_mbz(build_mbz(PACKAGE, now=NOW))


def cmid_of(files: dict[str, bytes], idnumber: str) -> str:
    for name, content in files.items():
        if name.endswith("/module.xml"):
            module = ET.fromstring(content)
            if module.findtext("idnumber") == idnumber:
                return module.attrib["id"]
    raise AssertionError(idnumber)


# --- the container ---------------------------------------------------------------------------


def test_the_archive_index_comes_first_and_counts_every_other_entry(built) -> None:
    members, files = built
    assert members[0].name == ".ARCHIVE_INDEX"
    lines = files[".ARCHIVE_INDEX"].decode("utf-8").splitlines()
    others = len(members) - 1
    assert lines[0] == f"Moodle archive file index. Count: {others}"
    assert len(lines) - 1 == others


def test_the_index_gives_each_file_its_size_and_each_folder_a_question_mark(
    built,
) -> None:
    _, files = built
    rows = [
        line.split("\t")
        for line in files[".ARCHIVE_INDEX"].decode("utf-8").splitlines()[1:]
    ]
    kinds = {path: (kind, size, when) for path, kind, size, when in rows}
    assert kinds["activities/"] == ("d", "0", "?")
    assert kinds["moodle_backup.xml"][0] == "f"
    assert int(kinds["moodle_backup.xml"][1]) == len(files["moodle_backup.xml"])


def test_the_members_follow_one_fixed_order_with_a_folder_before_what_it_holds(
    built,
) -> None:
    # Set order changes between runs; a sorted list does not. Without this the same package
    # could give different bytes in another process.
    members, _ = built
    names = [m.name + ("/" if m.isdir() else "") for m in members[1:]]
    assert names == sorted(names)
    assert any(m.isdir() for m in members)


def test_every_file_is_well_formed_xml(built) -> None:
    _, files = built
    for name, content in files.items():
        if name != ".ARCHIVE_INDEX":
            ET.fromstring(content)  # raises when a title or body broke the structure


def test_the_same_package_and_time_give_the_same_bytes() -> None:
    assert build_mbz(PACKAGE, now=NOW) == build_mbz(PACKAGE, now=NOW)


def test_another_time_gives_other_bytes() -> None:
    assert build_mbz(PACKAGE, now=NOW) != build_mbz(PACKAGE, now=NOW + 1)


def test_the_gzip_header_holds_no_time_or_name() -> None:
    data = build_mbz(PACKAGE, now=NOW)
    assert data[4:8] == b"\x00\x00\x00\x00"  # gzip mtime
    assert gzip.decompress(data)  # a valid gzip stream


# --- the files decision 0028 lists --------------------------------------------------------------


def test_the_course_level_files_are_all_present(built) -> None:
    _, files = built
    assert ALWAYS_PRESENT <= set(files)


def test_each_section_and_each_activity_has_its_files(built) -> None:
    _, files = built
    for section_dir in {n.split("/")[1] for n in files if n.startswith("sections/")}:
        assert f"sections/{section_dir}/section.xml" in files
        assert f"sections/{section_dir}/inforef.xml" in files
    names = {n for n in files if n.startswith("activities/")}
    page_dir = next(n.split("/")[1] for n in names if "/page.xml" in n)
    assign_dir = next(n.split("/")[1] for n in names if "/assign.xml" in n)
    for name in ("module", "page", "grades", "grade_history", "roles", "inforef"):
        assert f"activities/{page_dir}/{name}.xml" in files
    for name in (
        "module",
        "assign",
        "grades",
        "grade_history",
        "roles",
        "inforef",
        "grading",
    ):
        assert f"activities/{assign_dir}/{name}.xml" in files


def test_section_zero_is_written_and_the_package_sections_keep_their_numbers(
    built,
) -> None:
    _, files = built
    numbers = sorted(
        int(xml(files, n).findtext("number") or -1)
        for n in files
        if n.startswith("sections/") and n.endswith("/section.xml")
    )
    assert numbers == [0, 4, 5, 6, 7]


def test_a_section_lists_its_activities_in_order_in_sequence(built) -> None:
    _, files = built
    section = next(
        xml(files, n)
        for n in files
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and xml(files, n).findtext("number") == "4"
    )
    expected = [cmid_of(files, "wk-01-guide"), cmid_of(files, "wk-01-task")]
    assert section.findtext("sequence") == ",".join(expected)
    assert section.findtext("name") == "Week 1 — Publish a starter assistant"


def test_the_backup_xml_names_each_section_by_its_title_and_lists_each_activity(
    built,
) -> None:
    _, files = built
    backup = xml(files, "moodle_backup.xml")
    titles = {s.findtext("title") for s in backup.iter("section")}
    assert "Week 1 — Publish a starter assistant" in titles
    assert "0" in titles  # an unnamed section shows its number
    modules = {
        a.findtext("modulename")
        for a in backup.iter("activity")
        if a.findtext("moduleid")
    }
    assert modules == {"page", "assign"}
    assert backup.findtext("information/backup_release") == "5.3"


def test_the_backup_xml_carries_the_course_names_and_no_site_address(built) -> None:
    _, files = built
    backup = xml(files, "moodle_backup.xml")
    assert backup.findtext("information/original_course_shortname") == "SAMPLE-DOC-101"
    assert backup.findtext("information/original_wwwroot") == "http://localhost"
    assert b"://" not in b"".join(
        v for k, v in files.items() if k.endswith("moodle_backup.xml")
    ).replace(b"http://localhost", b"")


def test_the_course_file_names_the_course_and_turns_completion_on(built) -> None:
    _, files = built
    course = xml(files, "course/course.xml")
    assert course.findtext("shortname") == "SAMPLE-DOC-101"
    assert course.findtext("fullname") == "Build a Document Question Assistant"
    assert course.findtext("enablecompletion") == "1"


# --- activities --------------------------------------------------------------------------------


def test_module_xml_keeps_moodles_element_order_and_the_idnumber(built) -> None:
    _, files = built
    name = next(
        n for n in files if n.endswith("/module.xml") and b"wk-01-task" in files[n]
    )
    module = xml(files, name)
    assert [child.tag for child in module] == MODULE_XML_ORDER
    assert module.findtext("idnumber") == "wk-01-task"
    assert module.findtext("modulename") == "assign"


def test_a_submit_completion_is_automatic_and_other_activities_have_none(built) -> None:
    _, files = built
    for name, content in files.items():
        if not name.endswith("/module.xml"):
            continue
        module = ET.fromstring(content)
        expected = "2" if module.findtext("modulename") == "assign" else "0"
        assert module.findtext("completion") == expected


def test_the_assignment_has_points_marking_workflow_and_its_submission_types(
    built,
) -> None:
    _, files = built
    name = next(n for n in files if n.endswith("/assign.xml"))
    assign = xml(files, name).find("assign")
    assert assign is not None
    assert assign.findtext("grade") == "25"
    assert assign.findtext("markingworkflow") == "1"
    assert assign.findtext("completionsubmit") == "1"
    enabled = {
        pc.findtext("plugin"): pc.findtext("value")
        for pc in assign.iter("plugin_config")
        if pc.findtext("subtype") == "assignsubmission"
        and pc.findtext("name") == "enabled"
    }
    assert enabled["onlinetext"] == "1"
    assert enabled["file"] == "1"


def test_only_the_chosen_submission_types_are_enabled(tmp_path: Path) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"][1]["submission"] = ["onlinetext"]

    _, files = read_mbz(build_mbz(make_package(tmp_path, edit), now=NOW))
    name = next(
        n for n in files if n.endswith("/assign.xml") and b"Week 1 task" in files[n]
    )
    enabled = {
        pc.findtext("plugin"): pc.findtext("value")
        for pc in xml(files, name).iter("plugin_config")
        if pc.findtext("subtype") == "assignsubmission"
        and pc.findtext("name") == "enabled"
    }
    assert enabled["onlinetext"] == "1"
    assert enabled["file"] == "0"


def test_the_grade_item_has_the_idnumber_and_the_maximum(built) -> None:
    _, files = built
    name = next(
        n for n in files if n.endswith("/grades.xml") and b"wk-01-task" in files[n]
    )
    item = xml(files, name).find("grade_items/grade_item")
    assert item is not None
    assert item.findtext("idnumber") == "wk-01-task"
    assert item.findtext("grademax") == "25.00000"
    assert item.findtext("gradetype") == "1"
    assert item.findtext("itemmodule") == "assign"


def test_the_assignment_text_holds_the_marking_table(built) -> None:
    _, files = built
    name = next(n for n in files if n.endswith("/assign.xml"))
    intro = xml(files, name).findtext("assign/intro") or ""
    assert "marking-table" in intro
    assert "<script" not in intro


def test_a_page_holds_clean_html_and_the_standard_display_options(built) -> None:
    _, files = built
    name = next(n for n in files if n.endswith("/page.xml"))
    page = xml(files, name).find("page")
    assert page is not None
    assert page.findtext("contentformat") == "1"
    assert page.findtext("display") == "5"
    assert "<script" not in (page.findtext("content") or "")


def test_a_label_holds_its_text_as_its_intro(tmp_path: Path) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"].append(
            {
                "type": "label",
                "idnumber": "wk-01-note",
                "title": "Week 1 notes",
                "body": "weeks/01-guide.md",
            }
        )

    _, files = read_mbz(build_mbz(make_package(tmp_path, edit), now=NOW))
    name = next(n for n in files if n.endswith("/label.xml"))
    label = xml(files, name).find("label")
    assert label is not None
    assert label.findtext("name") == "Week 1 notes"
    assert (label.findtext("intro") or "").startswith("<")


# --- unlock rules ------------------------------------------------------------------------------


def test_a_section_with_an_unlock_rule_requires_that_activity_to_be_complete(
    built,
) -> None:
    _, files = built
    section = next(
        xml(files, n)
        for n in files
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and xml(files, n).findtext("number") == "5"
    )
    text = section.findtext("availabilityjson") or ""
    assert f'"cm":{cmid_of(files, "wk-01-task")}' in text
    assert '"type":"completion"' in text
    assert '"e":1' in text
    rule = json.loads(text)
    assert rule["op"] == "&"  # every condition must hold
    assert rule["showc"] == [True] * len(rule["c"])  # one show flag per condition


def test_the_first_section_is_open(built) -> None:
    _, files = built
    section = next(
        xml(files, n)
        for n in files
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and xml(files, n).findtext("number") == "4"
    )
    assert section.findtext("availabilityjson") == NULL


def test_a_start_date_becomes_a_date_condition_in_the_given_time_zone(
    tmp_path: Path,
) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["unlock"] = {"after": None, "start_date": "2026-12-19"}

    root = make_package(tmp_path, edit)
    _, files = read_mbz(build_mbz(root, now=NOW, timezone="Asia/Kolkata"))
    section = next(
        xml(files, n)
        for n in files
        if n.startswith("sections/")
        and n.endswith("/section.xml")
        and xml(files, n).findtext("number") == "4"
    )
    assert '"t":1797618600' in (section.findtext("availabilityjson") or "")
    _, utc = read_mbz(build_mbz(root, now=NOW))
    other = next(
        n for n in utc if n.endswith("/section.xml") and b"<number>4<" in utc[n]
    )
    assert '"t":1797638400' in (xml(utc, other).findtext("availabilityjson") or "")


def test_an_unknown_time_zone_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path), now=NOW, timezone="Mars/Olympus")
    assert "Mars/Olympus" in str(caught.value)


# --- what is refused ---------------------------------------------------------------------------


@pytest.mark.parametrize("total", [120, 80])
def test_a_package_whose_points_do_not_add_up_is_refused(
    tmp_path: Path, total: int
) -> None:
    """B1.2 rule 3. The shared validator still lists the rule as not checked (B8.2's sibling,
    B8.3's CK-03 variant, stays a valid B1 package), so the build checks it itself: with every
    marking table valid, `total_points` that differs from the 100 points of the assignments must
    not give a gradebook (review on #393)."""

    def edit(document: dict) -> None:
        document["course"]["total_points"] = total

    root = make_package(tmp_path, edit)
    with pytest.raises(BuildRefused) as caught:
        build_mbz(root, now=NOW)
    text = str(caught.value)
    assert "100" in text and str(total) in text and "total_points" in text


def test_the_points_problem_is_named_with_the_other_problems(tmp_path: Path) -> None:
    """One refusal names every problem (the module's rule): a total that is wrong and a marking
    table that does not add up are both in it, not only the first one found."""

    def edit(document: dict) -> None:
        document["course"]["total_points"] = 120
        document["sections"][0]["activities"][1]["points"] = (
            30  # its table adds up to 25
        )

    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path, edit), now=NOW)
    text = str(caught.value)
    assert "total_points" in text and "wk-01-task" in text


def test_a_protected_idnumber_is_refused_in_full_mode(tmp_path: Path) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"][1]["idnumber"] = "final-project"

    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path, edit), now=NOW)
    assert "final-project" in str(caught.value)


def test_a_package_with_validation_errors_is_not_built(tmp_path: Path) -> None:
    root = make_package(tmp_path)
    (root / "weeks" / "01-guide.md").unlink()
    with pytest.raises(BuildRefused) as caught:
        build_mbz(root, now=NOW)
    assert "01-guide.md" in str(caught.value)


def test_an_h5p_activity_is_refused_by_name(tmp_path: Path) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"].append(
            {
                "type": "h5p",
                "idnumber": "wk-01-practice",
                "title": "Practice",
                "graded": False,
                "file": "h5p/practice.h5p",
            }
        )

    root = make_package(tmp_path, edit)
    (root / "h5p").mkdir()
    (root / "h5p" / "practice.h5p").write_bytes(b"test data")
    with pytest.raises(BuildRefused) as caught:
        build_mbz(root, now=NOW)
    assert "wk-01-practice" in str(caught.value)
    assert "STUDIO_PRACTICE_ENABLED" in str(
        caught.value
    )  # off by default; see test_backup_h5pactivity


def test_a_url_activity_is_refused_until_b1_says_where_its_address_comes_from(
    tmp_path: Path,
) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"].append(
            {
                "type": "url",
                "idnumber": "wk-01-link",
                "title": "Link",
                "body": "weeks/01-guide.md",
            }
        )

    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path, edit), now=NOW)
    assert "wk-01-link" in str(caught.value)


def test_a_sections_only_package_needs_the_template_s_protected_section(
    tmp_path: Path,
) -> None:
    def edit(document: dict) -> None:
        document["course"]["mode"] = "sections-only"
        # In sections-only mode the first week waits for a task of the template course (B1.2).
        document["sections"][0]["unlock"] = {"after": "template-week-3-task"}

    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path, edit), now=NOW)
    assert "sections-only mode" in str(caught.value)
    assert "STUDIO_PROTECTED_SECTION" in str(caught.value)


def test_a_marking_table_that_does_not_add_up_is_refused(tmp_path: Path) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"][1]["points"] = (
            30  # the table adds up to 25
        )

    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path, edit), now=NOW)
    assert "wk-01-task" in str(caught.value)


# --- hostile input ------------------------------------------------------------------------------


def test_special_characters_in_a_title_stay_text(tmp_path: Path) -> None:
    title = 'Week <1> & "friends" ]]> </name><x/>'

    def edit(document: dict) -> None:
        document["sections"][0]["title"] = title
        document["sections"][0]["activities"][0]["title"] = title

    _, files = read_mbz(build_mbz(make_package(tmp_path, edit), now=NOW))
    section = next(
        n for n in files if n.endswith("/section.xml") and b"<number>4<" in files[n]
    )
    assert xml(files, section).findtext("name") == title
    page = next(n for n in files if n.endswith("/page.xml"))
    assert xml(files, page).findtext("page/name") == title
    assert not re.search(rb"<x\s*/>", files["moodle_backup.xml"])


def test_a_character_xml_cannot_hold_is_refused_by_name(tmp_path: Path) -> None:
    def edit(document: dict) -> None:
        document["sections"][0]["activities"][0]["title"] = "Week 1\x0b guide"

    with pytest.raises(BuildRefused) as caught:
        build_mbz(make_package(tmp_path, edit), now=NOW)
    assert "wk-01-guide" in str(caught.value)


def test_a_script_in_a_body_is_not_written(tmp_path: Path) -> None:
    root = make_package(tmp_path)
    guide = root / "weeks" / "01-guide.md"
    guide.write_text(
        guide.read_text(encoding="utf-8") + "\n<script>alert(1)</script>\n",
        encoding="utf-8",
    )
    _, files = read_mbz(build_mbz(root, now=NOW))
    everything = b"".join(files.values())
    assert b"alert(1)" not in everything  # the cleaning drops a script with its content
    assert b"script" not in everything.lower().replace(b"description", b"")

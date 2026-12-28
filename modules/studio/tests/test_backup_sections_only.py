"""The `sections-only` build (FR-S-07; PRD B1.4; design section 4 and section 12 item 13).

A `sections-only` file holds only the sections the package lists, to be restored by merging into a
course made from the template. It has no section 0, no course completion criteria, no badge, and none
of the template's protected items. The tests prove what the file holds; that Moodle merges it without
touching the template is proved only by the harness (design test row 500), never here.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml
from contracts import ValidationConfig

import studio.backup as backup
from studio.backup import BuildRefused, build_mbz, unlocks_outside_package
from studio.backup.protected import DEFAULT_PROTECTED, protected_findings
from studio.config import ConfigError, Settings
from test_backup_build import NOW, PACKAGE, make_package, read_mbz

PROTECTED_SECTION = 99  # a week number the sample package does not use
SECTION_ZERO_ID = 10  # the id the writer gives section 0 (SECTION_ID_BASE)


TEMPLATE_TASK = (
    "template-week-3-task"  # an activity of the template course, not in the package
)


def sections_only_package(tmp_path: Path, edit: object = None) -> Path:
    def change(document: dict) -> None:  # type: ignore[type-arg]
        document["course"]["mode"] = "sections-only"
        # B1.2: in sections-only mode every listed section has `after`; the first one's task is
        # in the template. The other weeks keep the previous week's task, as in `full`.
        document["sections"][0]["unlock"] = {"after": TEMPLATE_TASK}
        if edit is not None:
            edit(document)  # type: ignore[operator]

    return make_package(tmp_path, change)


def numbers_of(root: Path) -> list[int]:
    document = yaml.safe_load((root / "course.yaml").read_text(encoding="utf-8"))
    return [section["number"] for section in document["sections"]]


def build_files(root: Path, **options: object) -> dict[str, bytes]:
    options.setdefault("protected_section", PROTECTED_SECTION)
    return read_mbz(build_mbz(root, now=NOW, **options))[1]  # type: ignore[arg-type]


def section_folders(files: dict[str, bytes]) -> set[str]:
    return {name.split("/")[1] for name in files if name.startswith("sections/")}


# --- what the file holds ---------------------------------------------------------------------


def test_a_sections_only_build_holds_exactly_the_listed_sections(tmp_path) -> None:
    root = sections_only_package(tmp_path)
    files = build_files(root)
    ids = {f"section_{SECTION_ZERO_ID + 1 + i}" for i in range(len(numbers_of(root)))}
    assert section_folders(files) == ids


def test_there_is_no_section_zero_anywhere_in_the_file(tmp_path) -> None:
    files = build_files(sections_only_package(tmp_path))
    assert f"section_{SECTION_ZERO_ID}" not in section_folders(files)
    index = ET.fromstring(files["moodle_backup.xml"])
    listed = [
        s.findtext("sectionid")
        for s in index.iter("section")
        if s.find("sectionid") is not None
    ]
    assert str(SECTION_ZERO_ID) not in listed
    names = [n.findtext("name") for n in index.iter("setting")]
    assert f"section_{SECTION_ZERO_ID}_included" not in names
    for name, content in files.items():
        if name.endswith("/section.xml"):
            assert ET.fromstring(content).findtext("number") != "0"


def test_the_index_lists_only_those_sections_and_the_course_still_names_itself(
    tmp_path,
) -> None:
    root = sections_only_package(tmp_path)
    index = ET.fromstring(build_files(root)["moodle_backup.xml"])
    listed = [s.findtext("title") for s in index.find("information/contents/sections")]
    assert len(listed) == len(numbers_of(root))
    assert index.findtext("information/original_course_shortname")


def test_no_course_completion_criteria_and_no_badge(tmp_path) -> None:
    files = build_files(sections_only_package(tmp_path))
    assert len(ET.fromstring(files["completion.xml"])) == 0
    assert not [name for name in files if "badge" in name.lower()]
    index = ET.fromstring(files["moodle_backup.xml"])
    badges = [s for s in index.iter("setting") if s.findtext("name") == "badges"]
    assert [s.findtext("value") for s in badges] == ["0"]


def test_no_protected_idnumber_is_written_anywhere(tmp_path) -> None:
    files = build_files(sections_only_package(tmp_path))
    for name, content in files.items():
        for idnumber in DEFAULT_PROTECTED:
            assert idnumber.encode() not in content, name


def test_a_week_that_waits_for_a_template_task_is_written_without_that_rule(
    tmp_path,
) -> None:
    # A backup cannot point at an activity that is not in it, so the first week has no rule and the
    # later weeks keep theirs. The notes below tell the administrator to set it after the merge.
    root = sections_only_package(tmp_path)
    files = build_files(root)
    rules = [
        ET.fromstring(
            files[f"sections/section_{SECTION_ZERO_ID + 1 + i}/section.xml"]
        ).findtext("availabilityjson")
        for i in range(len(numbers_of(root)))
    ]
    assert rules[0] == "$@NULL@$"
    assert all(rule and "completion" in rule for rule in rules[1:])


def test_the_sections_that_wait_for_the_template_are_listed_by_name(tmp_path) -> None:
    root = sections_only_package(tmp_path)
    notes = unlocks_outside_package(root)
    assert len(notes) == 1
    first = numbers_of(root)[0]
    assert f"Section {first}" in notes[0] and TEMPLATE_TASK in notes[0]
    assert "after the merge" in notes[0]


def test_a_full_package_has_no_template_waits() -> None:
    assert unlocks_outside_package(PACKAGE) == []


def test_the_same_package_and_time_give_the_same_bytes(tmp_path) -> None:
    root = sections_only_package(tmp_path)
    once = build_mbz(root, now=NOW, protected_section=PROTECTED_SECTION)
    assert once == build_mbz(root, now=NOW, protected_section=PROTECTED_SECTION)


def test_a_full_build_is_unchanged_and_still_has_section_zero() -> None:
    plain = build_mbz(PACKAGE, now=NOW)
    # The setting concerns only sections-only: giving it to a full build changes nothing.
    assert plain == build_mbz(PACKAGE, now=NOW, protected_section=PROTECTED_SECTION)
    assert f"section_{SECTION_ZERO_ID}" in section_folders(read_mbz(plain)[1])


# --- what is refused -------------------------------------------------------------------------


def test_a_section_on_the_protected_number_is_refused_by_name(tmp_path) -> None:
    root = sections_only_package(tmp_path)
    taken = numbers_of(root)[1]
    with pytest.raises(BuildRefused) as refused:
        build_mbz(root, now=NOW, protected_section=taken)
    text = " ".join(refused.value.reasons)
    assert f"Section {taken} " in text and "STUDIO_PROTECTED_SECTION" in text


def test_without_a_protected_section_a_sections_only_build_says_to_set_it(
    tmp_path,
) -> None:
    root = sections_only_package(tmp_path)
    with pytest.raises(BuildRefused) as refused:
        build_mbz(root, now=NOW)
    assert "STUDIO_PROTECTED_SECTION" in " ".join(refused.value.reasons)


def test_a_full_build_does_not_need_a_protected_section() -> None:
    assert build_mbz(PACKAGE, now=NOW)


@pytest.mark.parametrize("mode", ["full", "sections-only"])
def test_a_protected_idnumber_is_refused_in_either_mode(tmp_path, mode) -> None:
    def rename(document: dict) -> None:  # type: ignore[type-arg]
        document["course"]["mode"] = mode
        document["sections"][-1]["activities"][0]["idnumber"] = "final-project"

    root = make_package(tmp_path, rename)
    with pytest.raises(BuildRefused) as refused:
        build_mbz(root, now=NOW, protected_section=PROTECTED_SECTION)
    assert "final-project" in " ".join(refused.value.reasons)


def test_an_idnumber_the_site_protects_is_refused_in_sections_only(tmp_path) -> None:
    root = sections_only_package(tmp_path)
    config = ValidationConfig(protected_idnumbers=("wk-02-guide",))
    with pytest.raises(BuildRefused) as refused:
        build_mbz(root, now=NOW, protected_section=PROTECTED_SECTION, config=config)
    assert "wk-02-guide" in " ".join(refused.value.reasons)


def test_a_build_asked_for_in_another_mode_than_the_package_says_is_refused(
    tmp_path,
) -> None:
    with pytest.raises(BuildRefused) as refused:
        build_mbz(PACKAGE, now=NOW, mode="sections-only", protected_section=1)
    text = " ".join(refused.value.reasons)
    assert "full" in text and "sections-only" in text
    with pytest.raises(BuildRefused):
        build_mbz(
            sections_only_package(tmp_path),
            now=NOW,
            mode="full",
            protected_section=PROTECTED_SECTION,
        )


def test_a_mode_that_matches_the_package_builds(tmp_path) -> None:
    root = sections_only_package(tmp_path)
    assert build_mbz(
        root, now=NOW, mode="sections-only", protected_section=PROTECTED_SECTION
    )
    assert build_mbz(PACKAGE, now=NOW, mode="full")


# --- the second check, on the finished tree --------------------------------------------------


def clean_tree(tmp_path: Path) -> dict[str, bytes]:
    files = build_files(sections_only_package(tmp_path))
    files.pop(".ARCHIVE_INDEX")
    return files


def findings(files: dict[str, bytes]) -> list[str]:
    return protected_findings(
        files, idnumbers=DEFAULT_PROTECTED, section=PROTECTED_SECTION
    )


def test_a_clean_tree_has_no_findings(tmp_path) -> None:
    assert findings(clean_tree(tmp_path)) == []


def test_a_protected_idnumber_in_an_activity_is_found(tmp_path) -> None:
    files = clean_tree(tmp_path)
    name = next(n for n in files if n.endswith("/module.xml"))
    own = ET.fromstring(files[name]).findtext("idnumber")
    assert own
    files[name] = files[name].replace(own.encode(), b"final-project")
    assert any("final-project" in f for f in findings(files))


def test_section_zero_and_the_protected_section_are_found(tmp_path) -> None:
    files = clean_tree(tmp_path)
    name = next(n for n in files if n.endswith("/section.xml"))
    original = files[name]
    number = ET.fromstring(original).findtext("number")
    files[name] = original.replace(
        f"<number>{number}</number>".encode(), b"<number>0</number>"
    )
    assert any("section 0" in f for f in findings(files))
    files[name] = original.replace(
        f"<number>{number}</number>".encode(),
        f"<number>{PROTECTED_SECTION}</number>".encode(),
    )
    assert any(f"section {PROTECTED_SECTION}" in f for f in findings(files))


def test_a_course_completion_criterion_is_found(tmp_path) -> None:
    files = clean_tree(tmp_path)
    files["completion.xml"] = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<course_completion><criteria><id>1</id></criteria></course_completion>"
    )
    assert any("completion" in f for f in findings(files))


def test_a_badge_is_found(tmp_path) -> None:
    files = clean_tree(tmp_path)
    files["badges.xml"] = b"<badges><badge><id>1</id></badge></badges>"
    assert any("badge" in f for f in findings(files))


def test_the_check_runs_on_the_finished_tree_before_the_file_is_written(
    tmp_path, monkeypatch
) -> None:
    real = backup.course_files

    def with_a_badge(course: object, now: int) -> dict[str, bytes]:
        files = real(course, now)  # type: ignore[arg-type]
        files["badges.xml"] = b"<badges><badge><id>1</id></badge></badges>"
        return files

    monkeypatch.setattr(backup, "course_files", with_a_badge)
    with pytest.raises(BuildRefused) as refused:
        build_mbz(
            sections_only_package(tmp_path),
            now=NOW,
            protected_section=PROTECTED_SECTION,
        )
    assert "badge" in " ".join(refused.value.reasons)


# --- the setting -----------------------------------------------------------------------------


def test_the_protected_section_has_no_default_and_is_read_from_the_environment() -> (
    None
):
    assert Settings.from_env({}).protected_section is None
    assert (
        Settings.from_env({"STUDIO_PROTECTED_SECTION": " 12 "}).protected_section == 12
    )


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "1e3", "x", "1_0", "1000000"])
def test_a_bad_protected_section_is_refused_and_the_message_names_the_variable(
    value,
) -> None:
    with pytest.raises(ConfigError) as error:
        Settings.from_env({"STUDIO_PROTECTED_SECTION": value})
    assert "STUDIO_PROTECTED_SECTION" in str(error.value)

"""The `.mbz` holds an `h5pactivity` for an `h5p` entry (FR-S-12, slice 6a; design 15.6, 15.9).

The shapes follow a test-data backup of a Moodle 5.3 lab site (an H5P activity with an uploaded
file). Every id here is made up. That Moodle restores such a file is proved only by a lab restore,
never by these tests (design 15.6, "Not verified").
"""

import hashlib
import io
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
import yaml
from h5p import Question, QuestionSet, write_question_set

import studio.backup.course_model as course_model
from studio import messages
from studio.backup import BuildRefused, build_mbz
from studio.config import ConfigError, Settings
from test_backup_build import MODULE_XML_ORDER, NOW, make_package, read_mbz, xml

NULL = "$@NULL@$"
IDNUMBER = "wk-01-practice"
FILE_NAME = "wk-01-practice.h5p"
FOLDER = "practice"


def practice_bytes(text: str = "What is 2 + 3?") -> bytes:
    """A real `.h5p` made by the shared writer, so the tests read what Studio will really get."""
    return write_question_set(
        QuestionSet(
            title="Check: Setup",
            questions=(Question(text=text, correct="5", distractors=("4", "6")),),
        )
    )


def with_practice(
    tmp_path: Path, data: bytes | None = None, *, second: bool = False
) -> Path:
    """The B8.2 sample with one `h5p` entry in week 1 (and a second in week 2 when asked)."""

    def add(document: dict) -> None:  # type: ignore[type-arg]
        def entry(idnumber: str, name: str) -> dict:  # type: ignore[type-arg]
            return {
                "type": "h5p",
                "idnumber": idnumber,
                "title": f"Practice {idnumber}",
                "graded": False,
                "file": f"{FOLDER}/{name}",
            }

        document["sections"][0]["activities"].insert(1, entry(IDNUMBER, FILE_NAME))
        if second:
            document["sections"][1]["activities"].insert(
                1, entry("wk-02-practice", "wk-02-practice.h5p")
            )

    root = make_package(tmp_path, add)
    (root / FOLDER).mkdir()
    (root / FOLDER / FILE_NAME).write_bytes(
        data if data is not None else practice_bytes()
    )
    if second:
        (root / FOLDER / "wk-02-practice.h5p").write_bytes(
            data if data is not None else practice_bytes()
        )
    return root


def build(root: Path, **options: object) -> dict[str, bytes]:
    options.setdefault("practice_enabled", True)
    return read_mbz(build_mbz(root, now=NOW, **options))[1]  # type: ignore[arg-type]


def folder_of(files: dict[str, bytes], idnumber: str = IDNUMBER) -> str:
    """The `activities/h5pactivity_<cmid>` folder of the activity whose idnumber is given."""
    found = [
        name.rsplit("/", 1)[0]
        for name in files
        if name.endswith("/module.xml")
        and "h5pactivity_" in name
        and ET.fromstring(files[name]).findtext("idnumber") == idnumber
    ]
    assert len(found) == 1, found
    return found[0]


def entries(files: dict[str, bytes]) -> list[ET.Element]:
    return list(xml(files, "files.xml"))


# --- the switch --------------------------------------------------------------------------------


def test_without_the_switch_an_h5p_entry_is_still_refused_by_name(tmp_path) -> None:
    root = with_practice(tmp_path)
    with pytest.raises(BuildRefused) as refused:
        build_mbz(root, now=NOW)
    assert refused.value.reasons == (messages.BUILD_H5P.format(idnumber=IDNUMBER),)
    assert "STUDIO_PRACTICE_ENABLED" in refused.value.reasons[0]


def test_with_the_switch_the_same_package_builds(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    assert folder_of(files).startswith("activities/h5pactivity_")


def test_a_package_without_h5p_builds_the_same_with_or_without_the_switch(
    tmp_path,
) -> None:
    root = make_package(tmp_path)
    assert build_mbz(root, now=NOW) == build_mbz(root, now=NOW, practice_enabled=True)


# --- the activity's own files ------------------------------------------------------------------


def test_the_activity_holds_its_six_files_and_no_grading_file(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    folder = folder_of(files)
    held = {
        name.removeprefix(folder + "/")
        for name in files
        if name.startswith(folder + "/")
    }
    assert held == {
        "module.xml",
        "h5pactivity.xml",
        "roles.xml",
        "grades.xml",
        "grade_history.xml",
        "inforef.xml",
    }


def test_module_xml_names_the_module_and_keeps_the_order_moodle_reads(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    module = xml(files, folder_of(files) + "/module.xml")
    assert [child.tag for child in module] == MODULE_XML_ORDER
    assert module.findtext("modulename") == "h5pactivity"
    assert module.findtext("idnumber") == IDNUMBER
    assert module.findtext("completion") == "0"  # practice is never graded or tracked
    assert module.findtext("availability") == NULL


def test_h5pactivity_xml_has_no_grade_and_tracks_attempts(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    activity = xml(files, folder_of(files) + "/h5pactivity.xml")
    inner = activity.find("h5pactivity")
    assert inner is not None
    assert inner.findtext("name") == f"Practice {IDNUMBER}"
    assert inner.findtext("grade") == "0"
    assert inner.findtext("enabletracking") == "1"
    assert inner.findtext("grademethod") == "1"
    assert inner.findtext("reviewmode") == "1"
    assert inner.findtext("displayoptions") == "15"
    assert inner.findtext("intro") == ""
    assert activity.get("modulename") == "h5pactivity"


def test_the_activity_has_no_grade_item_anywhere(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    own = xml(files, folder_of(files) + "/grades.xml")
    assert own.find("grade_items") is not None and len(own.find("grade_items")) == 0  # type: ignore[arg-type]
    assert b"h5pactivity" not in files["gradebook.xml"]


# --- the stored file ---------------------------------------------------------------------------


def test_the_h5p_file_is_stored_under_its_hash_and_is_the_same_bytes(tmp_path) -> None:
    data = practice_bytes()
    files = build(with_practice(tmp_path, data))
    digest = hashlib.sha1(data).hexdigest()
    assert files[f"files/{digest[:2]}/{digest}"] == data


def test_files_xml_describes_the_package_the_way_moodle_does(tmp_path) -> None:
    data = practice_bytes()
    files = build(with_practice(tmp_path, data))
    folder = folder_of(files)
    activity = xml(files, folder + "/module.xml").get("id")
    package = [e for e in entries(files) if e.findtext("filename") == FILE_NAME]
    assert len(package) == 1
    item = package[0]
    assert item.findtext("contenthash") == hashlib.sha1(data).hexdigest()
    assert item.findtext("component") == "mod_h5pactivity"
    assert item.findtext("filearea") == "package"
    assert item.findtext("itemid") == "0"
    assert item.findtext("filepath") == "/"
    assert item.findtext("filesize") == str(len(data))
    assert item.findtext("mimetype") == "application/zip.h5p"
    assert item.findtext("source") == FILE_NAME
    assert item.findtext("timecreated") == str(NOW)
    assert item.findtext("userid") == NULL  # no person: Studio writes no one's name
    assert item.findtext("author") == NULL
    assert item.findtext("contextid") is not None and activity is not None


def test_files_xml_also_holds_the_folder_entry_a_real_backup_has(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    folders = [e for e in entries(files) if e.findtext("filename") == "."]
    assert len(folders) == 1
    assert folders[0].findtext("contenthash") == hashlib.sha1(b"").hexdigest()
    assert folders[0].findtext("filesize") == "0"
    assert folders[0].findtext("component") == "mod_h5pactivity"


def test_inforef_lists_exactly_the_two_files_of_the_activity(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    listed = [
        node.findtext("id")
        for node in xml(files, folder_of(files) + "/inforef.xml").iter("file")
    ]
    own = [e.get("id") for e in entries(files)]
    assert sorted(listed) == sorted(own) and len(own) == 2


def test_file_ids_are_unique_and_the_two_activities_share_one_stored_copy(
    tmp_path,
) -> None:
    data = practice_bytes()
    files = build(with_practice(tmp_path, data, second=True))
    ids = [e.get("id") for e in entries(files)]
    assert (
        len(ids) == len(set(ids)) == 4
    )  # a package and a folder entry for each activity
    digest = hashlib.sha1(data).hexdigest()
    assert [n for n in files if n.startswith("files/") and n.endswith(digest)] == [
        f"files/{digest[:2]}/{digest}"
    ]


# --- where the activity is listed --------------------------------------------------------------


def test_the_backup_index_lists_the_activity_and_its_two_settings(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    folder = folder_of(files)
    key = folder.removeprefix("activities/")
    index = xml(files, "moodle_backup.xml")
    listed = [
        a for a in index.iter("activity") if a.findtext("modulename") == "h5pactivity"
    ]
    assert [a.findtext("directory") for a in listed] == [folder]
    settings = {
        s.findtext("name"): s.findtext("value")
        for s in index.iter("setting")
        if s.findtext("activity") == key
    }
    assert settings == {f"{key}_included": "1", f"{key}_userinfo": "0"}


def test_the_section_lists_the_activity_in_the_order_of_the_package(tmp_path) -> None:
    files = build(with_practice(tmp_path))
    cmid = xml(files, folder_of(files) + "/module.xml").get("id")
    section = xml(files, "sections/section_11/section.xml")
    sequence = (section.findtext("sequence") or "").split(",")
    assert sequence[1] == cmid  # inserted second in week 1, after the guide


def test_the_same_package_and_time_give_the_same_bytes(tmp_path) -> None:
    root = with_practice(tmp_path)
    assert build_mbz(root, now=NOW, practice_enabled=True) == build_mbz(
        root, now=NOW, practice_enabled=True
    )


# --- files the build refuses -------------------------------------------------------------------


def test_a_file_that_is_not_a_zip_is_refused_by_name(tmp_path) -> None:
    root = with_practice(tmp_path, b"this is not a zip file")
    with pytest.raises(BuildRefused) as refused:
        build(root)
    assert refused.value.reasons == (
        messages.BUILD_H5P_NOT_A_PACKAGE.format(
            idnumber=IDNUMBER, file=f"{FOLDER}/{FILE_NAME}"
        ),
    )


def test_a_zip_without_h5p_json_is_refused_by_name(tmp_path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("content/content.json", "{}")
    root = with_practice(tmp_path, buffer.getvalue())
    with pytest.raises(BuildRefused) as refused:
        build(root)
    assert refused.value.reasons == (
        messages.BUILD_H5P_NOT_A_PACKAGE.format(
            idnumber=IDNUMBER, file=f"{FOLDER}/{FILE_NAME}"
        ),
    )


def test_a_file_over_the_limit_is_refused_with_the_limit_in_the_message(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(course_model, "MAX_H5P_BYTES", 2**20)  # 1 MB for this test
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("h5p.json", "{}")
        archive.writestr("content/big.bin", b"x" * (2**20 + 1))
    root = with_practice(tmp_path, buffer.getvalue())
    with pytest.raises(BuildRefused) as refused:
        build(root)
    assert refused.value.reasons == (
        messages.BUILD_H5P_TOO_BIG.format(
            idnumber=IDNUMBER, file=f"{FOLDER}/{FILE_NAME}", limit="1 MB"
        ),
    )


def test_a_refused_h5p_does_not_hide_other_problems(tmp_path) -> None:
    root = with_practice(tmp_path, b"nope")

    def second_problem(document: dict) -> None:  # type: ignore[type-arg]
        document["course"]["fullname"] = "Bad \x01 name"

    document = yaml.safe_load((root / "course.yaml").read_text(encoding="utf-8"))
    second_problem(document)
    (root / "course.yaml").write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(BuildRefused) as refused:
        build(root)
    assert len(refused.value.reasons) >= 2


# --- the switch in the settings ----------------------------------------------------------------


def env(**more: str) -> dict[str, str]:
    return dict(more)


def test_the_switch_is_off_unless_a_site_turns_it_on() -> None:
    assert Settings.from_env(env()).practice_enabled is False
    assert Settings.from_env(env(STUDIO_PRACTICE_ENABLED="")).practice_enabled is False


@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), (" TRUE ", True), ("False", False), ("false", False)],
)
def test_the_switch_reads_true_and_false_only(value: str, expected: bool) -> None:
    assert (
        Settings.from_env(env(STUDIO_PRACTICE_ENABLED=value)).practice_enabled
        is expected
    )


@pytest.mark.parametrize("value", ["1", "yes", "on", "maybe", "tru"])
def test_any_other_value_stops_the_service_with_a_message_naming_the_variable(
    value,
) -> None:
    with pytest.raises(ConfigError) as error:
        Settings.from_env(env(STUDIO_PRACTICE_ENABLED=value))
    assert "STUDIO_PRACTICE_ENABLED" in str(error.value)
    assert value in str(error.value)

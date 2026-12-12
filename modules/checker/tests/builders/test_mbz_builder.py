"""The `.mbz`-to-B2 builder (FR-C-01; checker design §3.3, §9.2; decision 0003).

The backups here are small and made up: only the files and elements the builder reads, in the
layout seen in Moodle 5.3 backups (decision 0003 section 4). Real backups are not in Git.
"""

from __future__ import annotations

import gzip
import io
import tarfile
from decimal import Decimal
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pytest

from checker.builders import BackupInvalid, build_mbz_model, mbz
from contracts import validate_course_model

NULL = "$@NULL@$"
TABLE = (
    '<table data-marking-table="v1"><tr><th>Criterion</th><th>Points</th>'
    "<th>Full marks when</th><th>Check</th></tr>"
    "<tr><td>Demo</td><td>25</td><td>It opens</td><td>word_count:5</td></tr></table>"
)
AFTER_11 = '{"op":"&","showc":[true],"c":[{"type":"completion","cm":11,"e":1}]}'


def xml(tag: str, **fields: object) -> str:
    inner = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in fields.items())
    return f"<{tag}>{inner}</{tag}>"


def module(cmid: int, section: int, **over: object) -> str:
    fields: dict[str, object] = {
        "sectionid": section,
        "idnumber": NULL,
        "visible": 1,
        "completion": 0,
        "completiongradeitemnumber": NULL,
        "completionpassgrade": 0,
        "completionview": 0,
        "availability": NULL,
    }
    fields.update(over)
    return xml("module", **fields).replace("<module>", f'<module id="{cmid}">', 1)


def grades(*items: tuple[int, str]) -> str:
    body = "".join(
        xml("grade_item", itemtype="mod", gradetype=kind, grademax=top)
        for kind, top in items
    )
    return f"<activity_gradebook><grade_items>{body}</grade_items></activity_gradebook>"


def activity(name: str, mod: str, **fields: object) -> str:
    return f'<activity modulename="{mod}">{xml(mod, name=name, **fields)}</activity>'


def course_files() -> dict[str, str]:
    return {
        "moodle_backup.xml": "<moodle_backup><information/></moodle_backup>",
        "course/course.xml": xml(
            "course", shortname="DEMO", fullname="Demo course", enablecompletion=1
        ),
        "sections/section_1/section.xml": xml(
            "section",
            number=0,
            name=NULL,
            sequence="",
            visible=1,
            availabilityjson=NULL,
        ).replace("<section>", '<section id="1">', 1),
        "sections/section_2/section.xml": xml(
            "section",
            number=1,
            name="Week 1",
            sequence="12,11",
            visible=1,
            availabilityjson=NULL,
        ).replace("<section>", '<section id="2">', 1),
        "sections/section_3/section.xml": xml(
            "section",
            number=2,
            name="Week 2",
            sequence="13",
            visible=0,
            availabilityjson=AFTER_11,
        ).replace("<section>", '<section id="3">', 1),
        "activities/page_12/module.xml": module(12, 2, idnumber="wk-01-guide"),
        "activities/page_12/page.xml": activity(
            "Guide",
            "page",
            intro="",
            content='<p><img src="https://h.invalid/a.png"></p>',
        ),
        "activities/page_12/grades.xml": grades(),
        "activities/assign_11/module.xml": module(
            11, 2, idnumber="wk-01-task", completion=2
        ),
        "activities/assign_11/assign.xml": activity(
            "Task",
            "assign",
            intro=TABLE,
            grade=25,
            markingworkflow=1,
            completionsubmit=1,
        ),
        "activities/assign_11/grades.xml": grades((1, "25.00000")),
        "activities/h5pactivity_13/module.xml": module(13, 3),
        "activities/h5pactivity_13/h5pactivity.xml": activity(
            "Practice", "h5pactivity", intro=""
        ),
        "activities/h5pactivity_13/grades.xml": grades(),
        "completion.xml": "<course_completion>"
        + xml(
            "course_completion_criteria",
            criteriatype=4,
            module="assign",
            moduleinstance=11,
        )
        + xml(
            "course_completion_criteria",
            criteriatype=4,
            module="feedback",
            moduleinstance=99,
        )
        + xml("course_completion_aggr_methd", criteriatype=4, method=1)
        + "</course_completion>",
        "badges.xml": "<badges><badge><name>Finisher</name><criteria>"
        "<criterion><criteriatype>0</criteriatype><parameters/></criterion>"
        "<criterion><criteriatype>4</criteriatype><parameters><parameter>"
        "<name>course_7</name></parameter></parameters></criterion>"
        "<criterion><criteriatype>1</criteriatype><parameters><parameter>"
        "<name>module_11</name></parameter></parameters></criterion>"
        "</criteria></badge></badges>",
    }


def write(path: Path, files: dict[str, str]) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for name, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


Doc = dict[str, Any]


@pytest.fixture
def files() -> dict[str, str]:
    return course_files()


def build(tmp_path: Path, files: dict[str, str], **options: Any) -> Doc:
    return build_mbz_model(write(tmp_path / "c.mbz", files), **options).model


def test_the_model_is_valid_b2_with_the_mbz_source(
    tmp_path: Path, files: dict[str, str]
) -> None:
    model = build(tmp_path, files)
    assert validate_course_model(model).ok
    assert model["source"] == {"kind": "mbz", "mode": "full", "timezone": None}
    assert model["course"] == {
        "shortname": "DEMO",
        "fullname": "Demo course",
        "completion_enabled": True,
        "total_points": None,
    }


def test_sections_follow_their_number_and_activities_the_sequence(
    tmp_path: Path, files: dict[str, str]
) -> None:
    sections = build(tmp_path, files)["sections"]
    assert [s["number"] for s in sections] == [0, 1, 2]
    assert [s["title"] for s in sections] == [None, "Week 1", "Week 2"]
    assert [s["idnumber"] for s in sections] == [None, None, None]
    assert [a["cmid"] for a in sections[1]["activities"]] == [12, 11]
    assert sections[2]["visible"] is False
    assert sections[2]["availability"]["c"] == [
        {"type": "completion", "cm": 11, "e": 1}
    ]


def test_module_names_become_b1_names_and_null_idnumbers_are_null(
    tmp_path: Path, files: dict[str, str]
) -> None:
    sections = build(tmp_path, files)["sections"]
    assert [a["type"] for a in sections[1]["activities"]] == ["page", "assignment"]
    practice = sections[2]["activities"][0]
    assert (practice["type"], practice["idnumber"]) == ("h5p", None)


def test_an_assignment_carries_grade_workflow_table_and_completion(
    tmp_path: Path, files: dict[str, str]
) -> None:
    task = build(tmp_path, files)["sections"][1]["activities"][1]
    assert task["grade_item"] == {"max_grade": Decimal("25.00000")}
    assert str(task["grade_item"]["max_grade"]) == "25.00000"  # exact, never a float
    assert task["marking_workflow"] is True
    assert task["marking_table"] == {"present": True, "points_total": 25}
    assert task["completion"] == {
        "tracking": "automatic",
        "view": False,
        "submit": True,
        "use_grade": False,
        "pass_grade": False,
    }


@pytest.mark.parametrize("kind", [0, 3], ids=["none", "text"])
def test_a_grade_that_is_none_or_text_gives_no_grade_item(
    tmp_path: Path, files: dict[str, str], kind: int
) -> None:
    files["activities/assign_11/grades.xml"] = grades((kind, "100.00000"))
    task = build(tmp_path, files)["sections"][1]["activities"][1]
    assert task["grade_item"] is None


def test_a_scale_assignment_is_graded_and_reported(
    tmp_path: Path, files: dict[str, str]
) -> None:
    files["activities/assign_11/grades.xml"] = grades((2, "3.00000"))
    built = build_mbz_model(write(tmp_path / "c.mbz", files))
    task = built.model["sections"][1]["activities"][1]
    assert task["grade_item"] == {"max_grade": Decimal("3.00000")}
    assert built.scale_cmids == (11,)


def test_a_table_without_the_marker_attribute_is_not_a_marking_table(
    tmp_path: Path, files: dict[str, str]
) -> None:
    files["activities/assign_11/assign.xml"] = activity(
        "Task", "assign", intro="<table></table>", markingworkflow=0, completionsubmit=0
    )
    task = build(tmp_path, files)["sections"][1]["activities"][1]
    assert task["marking_table"] == {"present": False, "points_total": None}
    assert task["marking_workflow"] is False


def test_media_refs_come_from_the_html_bodies(
    tmp_path: Path, files: dict[str, str]
) -> None:
    guide = build(tmp_path, files)["sections"][1]["activities"][0]
    assert guide["media_refs"] == ["https://h.invalid/a.png"]


def test_completion_criteria_keep_a_missing_target(
    tmp_path: Path, files: dict[str, str]
) -> None:
    assert build(tmp_path, files)["course_completion"] == {
        "criteria": [
            {"type": "activity", "cmid": 11, "idnumber": "wk-01-task"},
            {"type": "activity", "cmid": 99, "idnumber": None},
        ]
    }


def test_badge_criteria_never_reuse_the_completion_numbers(
    tmp_path: Path, files: dict[str, str]
) -> None:
    (badge,) = build(tmp_path, files)["badges"]
    assert badge["name"] == "Finisher"
    assert badge["criteria"] == [
        {"type": "badge-criteriatype-0", "cmid": None, "idnumber": None},
        {"type": "course", "cmid": None, "idnumber": None},
        {"type": "activity", "cmid": 11, "idnumber": "wk-01-task"},
    ]


def test_absent_completion_and_badge_files_are_null(
    tmp_path: Path, files: dict[str, str]
) -> None:
    del files["completion.xml"], files["badges.xml"]
    model = build(tmp_path, files)
    assert (model["course_completion"], model["badges"]) == (None, None)


def test_the_target_total_is_only_what_the_caller_gives(
    tmp_path: Path, files: dict[str, str]
) -> None:
    total = Decimal("100")
    assert build(tmp_path, files, total_points=total)["course"]["total_points"] == total


@pytest.mark.parametrize("name", ["../evil.xml", "/etc/passwd.xml", "a/../../x.xml"])
def test_an_unsafe_member_name_is_refused(
    tmp_path: Path, files: dict[str, str], name: str
) -> None:
    files[name] = "<x/>"
    with pytest.raises(BackupInvalid, match="unsafe"):
        build(tmp_path, files)


def test_a_link_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c.mbz"
    with tarfile.open(path, "w:gz") as archive:
        link = tarfile.TarInfo("moodle_backup.xml")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        archive.addfile(link)
    with pytest.raises(BackupInvalid, match="unsafe"):
        build_mbz_model(path)


def test_too_many_entries_or_too_much_data_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    with pytest.raises(BackupInvalid, match="entries"):
        build(tmp_path, files, max_entries=3)
    with pytest.raises(BackupInvalid, match="larger"):
        build(tmp_path, files, max_unpacked_bytes=100)


def test_a_document_type_declaration_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    files["course/course.xml"] = '<!DOCTYPE c [<!ENTITY a "aaaa">]><course>&a;</course>'
    with pytest.raises(BackupInvalid, match="course/course.xml"):
        build(tmp_path, files)


@pytest.mark.parametrize(
    "change",
    [
        {"course/course.xml": None},
        {"course/course.xml": "<course>"},
        {"activities/assign_11/assign.xml": None},
        {"activities/assign_11/grades.xml": grades((1, "lots"))},
        {"sections/section_3/section.xml": None},
    ],
    ids=["no course", "bad xml", "no settings file", "bad number", "no section"],
)
def test_a_backup_that_cannot_be_read_builds_no_model(
    tmp_path: Path, files: dict[str, str], change: dict[str, str | None]
) -> None:
    for name, text in change.items():
        if text is None:
            del files[name]
        else:
            files[name] = text
    with pytest.raises(BackupInvalid):
        build(tmp_path, files)


def test_a_file_that_is_not_a_backup_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c.mbz"
    path.write_bytes(b"not an archive")
    with pytest.raises(BackupInvalid):
        build_mbz_model(path)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-16-le"])
def test_a_document_type_is_refused_in_any_encoding(encoding: str) -> None:
    from checker.builders import mbz

    declared = "utf-8" if encoding == "utf-8" else "utf-16"
    document = (
        f'<?xml version="1.0" encoding="{declared}"?>'
        '<!DOCTYPE course [<!ENTITY x "expanded">]><course><fullname>&x;</fullname></course>'
    )
    with pytest.raises(BackupInvalid):
        mbz._parse(
            {"course/course.xml": document.encode(encoding)}, "course/course.xml"
        )


# -- review of #351: a backup that cannot be read is always BackupInvalid -------------------

PAGE = "activities/page_12/module.xml"
GRADES = "activities/assign_11/grades.xml"
LONG = "9" * 5000


def swap(files: dict[str, str], name: str, old: str, new: str) -> None:
    assert old in files[name]
    files[name] = files[name].replace(old, new)


def refused(tmp_path: Path, files: dict[str, str]) -> None:
    with pytest.raises(BackupInvalid):
        build(tmp_path, files)


def test_an_availability_nested_very_deep_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    deep = "[" * 200_000
    swap(files, PAGE, f"<availability>{NULL}<", f"<availability>{deep}<")
    refused(tmp_path, files)


def test_an_activity_folder_with_a_very_long_number_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    for name in [n for n in files if n.startswith("activities/page_12/")]:
        files[name.replace("page_12", f"page_{LONG}")] = files.pop(name)
    refused(tmp_path, files)


def test_a_badge_parameter_with_a_very_long_number_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    swap(files, "badges.xml", "module_11", f"module_{LONG}")
    refused(tmp_path, files)


@pytest.mark.parametrize(
    "value", ["NaN", "sNaN", "Infinity", "-Infinity", "1E+999999999", "100000"]
)
def test_a_grade_maximum_that_is_not_a_real_grade_is_refused(
    tmp_path: Path, files: dict[str, str], value: str
) -> None:
    swap(files, GRADES, "25.00000", value)
    refused(tmp_path, files)


def test_the_largest_grade_moodle_can_store_is_read(
    tmp_path: Path, files: dict[str, str]
) -> None:
    swap(files, GRADES, "25.00000", "99999.99999")
    build(tmp_path, files)


def test_two_activities_with_one_number_are_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    for name in [n for n in files if n.startswith("activities/page_12/")]:
        copy = name.replace("page_12", "url_12").replace("page.xml", "url.xml")
        files[copy] = files[name].replace('modulename="page"', 'modulename="url"')
    files["activities/url_12/url.xml"] = activity("Link", "url", intro="")
    with pytest.raises(BackupInvalid, match="repeats"):
        build(tmp_path, files)


def test_two_sections_with_one_number_are_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    swap(files, "sections/section_3/section.xml", "<number>2<", "<number>1<")
    with pytest.raises(BackupInvalid, match="repeats"):
        build(tmp_path, files)


def test_an_unknown_completion_code_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    swap(files, PAGE, "<completion>0<", "<completion>7<")
    refused(tmp_path, files)


def test_a_file_name_that_appears_twice_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c.mbz"
    with tarfile.open(path, "w:gz") as archive:
        for _ in range(2):
            info = tarfile.TarInfo("moodle_backup.xml")
            info.size = 0
            archive.addfile(info, io.BytesIO(b""))
    with pytest.raises(BackupInvalid, match="unsafe"):
        build_mbz_model(path)


def test_one_xml_file_over_the_limit_is_refused(
    tmp_path: Path, files: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mbz, "MAX_XML_BYTES", 10)
    refused(tmp_path, files)


def long_name_chain() -> bytes:
    """2,000 GNU long-name headers, each naming the next: tarfile reads them recursively."""
    header = tarfile.TarInfo("././@LongLink")
    header.type = tarfile.GNUTYPE_LONGNAME
    header.size = 2
    return (header.tobuf(tarfile.GNU_FORMAT) + b"a".ljust(512, b"\0")) * 2000


def pax(headers: dict[str, str]) -> bytes:
    info = tarfile.TarInfo("moodle_backup.xml")
    info.pax_headers = headers
    return info.tobuf(tarfile.PAX_FORMAT)


def long_pax_length() -> bytes:
    """A pax record whose own length field is 5,000 digits."""
    header = tarfile.TarInfo("pax")
    header.type = tarfile.XHDTYPE
    record = b"9" * 5000 + b" path=a\n"
    header.size = len(record)
    return header.tobuf(tarfile.USTAR_FORMAT) + record.ljust(5120, b"\0")


@pytest.mark.parametrize(
    "damage",
    [
        long_name_chain(),
        long_pax_length(),
        pax({"GNU.sparse.map": "a,b"}),
        pax({"GNU.sparse.major": "1", "GNU.sparse.minor": "0"}),
    ],
    ids=["long-name-chain", "pax-length", "sparse-map", "sparse-version"],
)
def test_a_damaged_tar_header_is_refused(tmp_path: Path, damage: bytes) -> None:
    path = tmp_path / "c.mbz"
    path.write_bytes(gzip.compress(damage + b"\0" * 1024))
    with pytest.raises(BackupInvalid):
        build_mbz_model(path)


def test_damaged_compressed_data_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    data = bytearray(write(tmp_path / "good.mbz", files).read_bytes())
    data[10:40] = b"\xff" * 30  # the deflate stream, just after the gzip header
    path = tmp_path / "c.mbz"
    path.write_bytes(bytes(data))
    with pytest.raises(BackupInvalid):
        build_mbz_model(path)

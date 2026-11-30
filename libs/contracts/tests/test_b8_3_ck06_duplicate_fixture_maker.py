"""CK-06 duplicate-idnumber fixture maker (PRD B8.3, C2.3): tests on a SYNTHETIC backup built in a temp folder.

These prove the tool's behaviour only. They do not use the real B8.2 backup, so they do NOT show that the
real fixture fires only CK-06 or that the checker finds anything.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from .helpers import ROOT
from .test_b8_3_ck08_fixture_maker import _index, _make_mbz, _module_xml, _read

TOOL = ROOT / "testdata" / "b8-3-planted-errors" / "make_ck06_duplicate_fixture.py"

GRADES_TASK = (
    b"<activity_gradebook><grade_items><grade_item><idnumber>wk-01-task</idnumber>"
    b"</grade_item></grade_items></activity_gradebook>"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_ck06_duplicate_fixture", TOOL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_ck06_duplicate_fixture"] = module
    # No .pyc: the dataset tests scan this folder and must not find a __pycache__ in it.
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


tool = _load()


def _members() -> dict[str, bytes]:
    # Ids deliberately differ from any real backup: the tool must discover them.
    members = {
        "moodle_backup.xml": b"<moodle_backup/>",
        "completion.xml": b"<course_completion/>",
        "activities/assign_11/module.xml": _module_xml(11, "assign", "wk-01-task"),
        "activities/assign_11/grades.xml": GRADES_TASK,
        "activities/page_12/module.xml": _module_xml(12, "page", "wk-01-guide"),
        "activities/page_12/page.xml": b"<activity><page><name>Guide</name></page></activity>",
        "activities/page_13/module.xml": _module_xml(13, "page", "wk-02-guide"),
    }
    members[".ARCHIVE_INDEX"] = _index(members)
    return members


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return _make_mbz(tmp_path / "b8-2.mbz", _members())


def _run(*args: str) -> int:
    return int(tool.main(list(args)))


def _args(source: Path, out: Path, src: str = "wk-01-guide", dup: str = "wk-01-task"):
    return [
        "--input",
        str(source),
        "--output",
        str(out),
        "--source-idnumber",
        src,
        "--duplicate-of",
        dup,
    ]


def test_a_page_takes_the_idnumber_of_a_task_and_nothing_else_changes(
    source: Path, tmp_path: Path
) -> None:
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out)) == 0
    before, after = _read(source), _read(out)
    assert sorted(n for n in before if before[n] != after[n]) == [
        ".ARCHIVE_INDEX",
        "activities/page_12/module.xml",
    ]
    assert b"<idnumber>wk-01-task</idnumber>" in after["activities/page_12/module.xml"]
    assert b"wk-01-guide" not in after["activities/page_12/module.xml"]
    assert set(before) == set(after)  # no activity added or removed
    # No stale occurrence of the original ID number is left in any member of the archive.
    for name, data in after.items():
        assert b"<idnumber>wk-01-guide</idnumber>" not in data, name
    assert (
        before["activities/assign_11/module.xml"]
        == after["activities/assign_11/module.xml"]
    )


def test_the_index_size_of_the_edited_file_is_updated(
    source: Path, tmp_path: Path
) -> None:
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out)) == 0
    after = _read(out)
    line = next(
        line
        for line in after[".ARCHIVE_INDEX"].decode().splitlines()
        if line.startswith("activities/page_12/module.xml\t")
    )
    assert line.split("\t")[2] == str(len(after["activities/page_12/module.xml"]))


def test_the_grade_item_idnumber_follows_the_module_idnumber(
    source: Path, tmp_path: Path
) -> None:
    # A graded activity keeps its idnumber in module.xml and in its grade item: both must change together.
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out, src="wk-01-task", dup="wk-02-guide")) == 0
    after = _read(out)
    assert b"wk-02-guide" in after["activities/assign_11/module.xml"]
    assert b"wk-02-guide" in after["activities/assign_11/grades.xml"]
    assert b"wk-01-task" not in after["activities/assign_11/grades.xml"]


def test_the_report_names_the_files_hashes_and_says_synthetic(
    source: Path, tmp_path: Path
) -> None:
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out)) == 0
    report = json.loads(Path(f"{out}.report.json").read_text())
    assert report["fixture"] == "synthetic"
    assert report["moodle_modified"] is False
    assert report["input_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert report["output_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    edited = report["files_edited"]["activities/page_12/module.xml"]
    before = _read(source)["activities/page_12/module.xml"]
    assert edited["sha256_before"] == hashlib.sha256(before).hexdigest()
    assert edited["sha256_after"] != edited["sha256_before"]
    assert report["activities_removed"] == 0


def test_the_same_input_gives_the_same_output_every_time(
    source: Path, tmp_path: Path
) -> None:
    first, second = tmp_path / "a.synthetic.mbz", tmp_path / "b.synthetic.mbz"
    assert _run(*_args(source, first)) == 0
    assert _run(*_args(source, second)) == 0
    assert first.read_bytes() == second.read_bytes()


def test_dry_run_writes_nothing(
    source: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out), "--dry-run") == 0
    assert not out.exists() and not Path(f"{out}.report.json").exists()
    assert json.loads(capsys.readouterr().out)["dry_run"] is True


def test_check_accepts_its_own_output_and_rejects_a_tampered_one(
    source: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out)) == 0
    assert _run(*_args(source, out), "--check") == 0
    tampered = _members()
    tampered["activities/page_13/module.xml"] = _module_xml(13, "page", "other")
    bad = _make_mbz(tmp_path / "bad.synthetic.mbz", tampered)
    assert _run(*_args(source, bad), "--check") == 1
    assert "differs" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("src", "dup", "message"),
    [
        ("wk-01-task", "wk-01-task", "same idnumber"),
        ("missing", "wk-01-task", "found 0"),
        ("wk-01-guide", "missing", "found 0"),
        (" ", "wk-01-task", "must not be blank"),
    ],
)
def test_bad_idnumbers_are_refused_with_a_message(
    source: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    src: str,
    dup: str,
    message: str,
) -> None:
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out, src=src, dup=dup)) == 1
    assert message in capsys.readouterr().err
    assert not out.exists()


def test_the_output_must_be_labelled_synthetic_and_never_overwrites(
    source: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(*_args(source, tmp_path / "plain.mbz")) == 1
    assert "synthetic" in capsys.readouterr().err
    out = tmp_path / "ck-06.synthetic.mbz"
    out.write_bytes(b"keep me")
    assert _run(*_args(source, out)) == 1
    assert out.read_bytes() == b"keep me"
    assert _run(*_args(source, source)) == 1  # input is never the output


def test_an_idnumber_left_behind_elsewhere_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    members = _members()
    members["gradebook.xml"] = (
        b"<gradebook><idnumber>wk-01-guide</idnumber></gradebook>"
    )
    members[".ARCHIVE_INDEX"] = _index(members)
    source = _make_mbz(tmp_path / "b8-2.mbz", members)
    out = tmp_path / "ck-06.synthetic.mbz"
    assert _run(*_args(source, out)) == 1
    assert "also appears in gradebook.xml" in capsys.readouterr().err
    assert not out.exists()


def test_a_stale_archive_index_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    members = _members()
    members[".ARCHIVE_INDEX"] = members[".ARCHIVE_INDEX"].replace(
        b"activities/page_12/module.xml\tf\t",
        b"activities/page_12/module.xml\tf\t9",
    )
    source = _make_mbz(tmp_path / "b8-2.mbz", members)
    assert _run(*_args(source, tmp_path / "ck-06.synthetic.mbz")) == 1
    assert "does not match the file" in capsys.readouterr().err

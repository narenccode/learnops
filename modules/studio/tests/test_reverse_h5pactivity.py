"""FR-S-12, slice 6b: reverse import reads an `h5pactivity` back as an `h5p` entry (design 15.6, 15.9).

The backups are built by the Studio writer (slice 6a) and changed by hand to show what goes wrong in
one that was edited or damaged. Every id and name is made up. That a real Moodle 5.3 export reads the
same way is shown only in the lab. Test data only.
"""

from __future__ import annotations

import hashlib
import io
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_backup_build import NOW, make_package, read_mbz
from test_backup_h5pactivity import (
    FILE_NAME,
    FOLDER,
    IDNUMBER,
    practice_bytes,
    with_practice,
)
from test_reverse_import import edit_xml

from studio.backup import build_mbz
from studio.backup.archive import INDEX_NAME, write_mbz
from studio.reverse import ImportResult, Limits, ReverseRefused, import_mbz
from studio.reverse import archive as archive_module
from studio.reverse.archive import read_stored_files

PATH = f"{FOLDER}/{IDNUMBER}.h5p"


def files_of(root: Path, **options: Any) -> dict[str, bytes]:
    """The files of a built backup, without its archive index (`write_mbz` writes a new one)."""
    files = read_mbz(build_mbz(root, now=NOW, practice_enabled=True, **options))[1]
    files.pop(INDEX_NAME)
    return files


def stored(files: dict[str, bytes]) -> str:
    """The path of the one `.h5p` copy kept in the backup (`files/<hh>/<hash>`)."""
    found = [name for name in files if name.startswith("files/") and "/" in name[6:]]
    assert len(found) == 1, found
    return found[0]


def pack(tmp_path: Path, files: dict[str, bytes]) -> Path:
    path = tmp_path / "backup.mbz"
    path.write_bytes(write_mbz(files, now=NOW))
    return path


def entry_of(result: ImportResult, idnumber: str = IDNUMBER) -> dict[str, Any]:
    document = yaml.safe_load(result.files["course.yaml"])
    found = [
        activity
        for section in document["sections"]
        for activity in section["activities"]
        if activity["idnumber"] == idnumber
    ]
    assert len(found) == 1, found
    return found[0]  # type: ignore[no-any-return]


def left_out(result: ImportResult, kind: str = "not_imported") -> list[str]:
    return [f"{item.place} {item.message}" for item in result.report.of(kind)]


def swap_stored(files: dict[str, bytes], data: bytes) -> None:
    """Replace the kept `.h5p` with other bytes and make the listing agree with them."""
    old = stored(files)
    digest = hashlib.sha1(data).hexdigest()
    del files[old]
    files[f"files/{digest[:2]}/{digest}"] = data

    def relist(root: ET.Element) -> None:
        for item in root.findall("file"):
            if item.findtext("filename") == FILE_NAME:
                item.find("contenthash").text = digest  # type: ignore[union-attr]
                item.find("filesize").text = str(len(data))  # type: ignore[union-attr]

    edit_xml(files, "files.xml", relist)


def big_h5p(size: int) -> bytes:
    """A valid `.h5p` (a zip with `h5p.json`) of about `size` bytes that does not shrink when stored."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as package:
        package.writestr("h5p.json", "{}")
        package.writestr("content/pad.bin", bytes(range(256)) * (size // 256))
    return buffer.getvalue()


def many_practice(tmp_path: Path, data: bytes, count: int) -> Path:
    """The B8.2 sample with `count` practice items in week 1, every one with the same `.h5p` bytes."""

    def add(document: dict[str, Any]) -> None:
        for number in range(1, count + 1):
            document["sections"][0]["activities"].append(
                {
                    "type": "h5p",
                    "idnumber": f"wk-01-practice-{number}",
                    "title": f"Practice {number}",
                    "graded": False,
                    "file": f"{FOLDER}/wk-01-practice-{number}.h5p",
                }
            )

    root = make_package(tmp_path, add)
    (root / FOLDER).mkdir()
    for number in range(1, count + 1):
        (root / FOLDER / f"wk-01-practice-{number}.h5p").write_bytes(data)
    return root


# --- what comes back ---------------------------------------------------------------------------


def test_an_h5pactivity_comes_back_as_an_h5p_entry_that_is_never_graded(
    tmp_path: Path,
) -> None:
    result = import_mbz(pack(tmp_path, files_of(with_practice(tmp_path / "a"))))
    entry = entry_of(result)
    assert entry == {
        "type": "h5p",
        "idnumber": IDNUMBER,
        "title": f"Practice {IDNUMBER}",
        "graded": False,
        "file": PATH,
    }
    assert result.ok
    assert not [text for text in left_out(result) if IDNUMBER in text]


def test_its_file_comes_back_byte_for_byte_and_is_not_text(tmp_path: Path) -> None:
    data = practice_bytes("What is 4 + 4?")
    result = import_mbz(pack(tmp_path, files_of(with_practice(tmp_path / "a", data))))
    assert result.binary_files == {PATH: data}
    assert (
        PATH not in result.files
    )  # `files` stays text only; existing callers see no change


def test_a_backup_with_no_practice_item_has_no_binary_files(tmp_path: Path) -> None:
    plain = pack(
        tmp_path,
        files_of(
            Path(__file__).parents[3] / "testdata" / "b8-2-sample-course" / "package"
        ),
    )
    assert import_mbz(plain).binary_files == {}


def test_two_activities_that_share_one_stored_copy_both_come_back(
    tmp_path: Path,
) -> None:
    root = with_practice(tmp_path / "a", second=True)
    files = files_of(root)
    assert len([name for name in files if name.startswith("files/")]) == 1
    result = import_mbz(pack(tmp_path, files))
    assert set(result.binary_files) == {PATH, f"{FOLDER}/wk-02-practice.h5p"}
    assert result.ok


def test_the_imported_package_builds_again_with_the_same_h5p_bytes(
    tmp_path: Path,
) -> None:
    """Import, build from the result, import again: nothing changes (module rule 8, in the library)."""
    first = import_mbz(pack(tmp_path, files_of(with_practice(tmp_path / "a"))))
    assert first.ok
    folder = tmp_path / "again"
    for name, text in first.files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    for name, data in first.binary_files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    second_files = files_of(folder)
    again = tmp_path / "second.mbz"
    again.write_bytes(write_mbz(second_files, now=NOW))
    result = import_mbz(again)
    assert result.files == first.files
    assert result.binary_files == first.binary_files


# --- what is left out, and why -----------------------------------------------------------------


def test_an_activity_without_an_idnumber_is_not_imported_and_its_file_is_not_kept(
    tmp_path: Path,
) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    name = next(
        n
        for n in files
        if n.endswith("/module.xml")
        and ET.fromstring(files[n]).findtext("idnumber") == IDNUMBER
    )
    edit_xml(files, name, lambda root: setattr(root.find("idnumber"), "text", ""))
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any("idnumber" in text for text in left_out(result))


def test_a_protected_h5p_activity_is_left_out_and_named(tmp_path: Path) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    name = next(
        n
        for n in files
        if n.endswith("/module.xml")
        and ET.fromstring(files[n]).findtext("idnumber") == IDNUMBER
    )
    edit_xml(
        files,
        name,
        lambda root: setattr(root.find("idnumber"), "text", "final-project"),
    )
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any("final-project" in text for text in left_out(result, "protected"))


def test_a_file_that_is_not_in_the_archive_is_reported_by_item(tmp_path: Path) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    del files[stored(files)]
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text and "file" in text for text in left_out(result))
    assert not [i for i in result.report.of("problem") if IDNUMBER in i.message]


def test_a_stored_file_that_does_not_match_its_hash_is_not_kept(tmp_path: Path) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    files[stored(files)] = practice_bytes("Edited after the backup was made")
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text and "match" in text for text in left_out(result))


@pytest.mark.parametrize(
    "data",
    [b"This is not a zip file", b"PK\x05\x06" + b"\x00" * 18],
    ids=["text", "empty-zip"],
)
def test_a_file_that_is_not_an_h5p_package_is_not_kept(
    tmp_path: Path, data: bytes
) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    swap_stored(files, data)
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text and "h5p.json" in text for text in left_out(result))


def test_a_zip_without_h5p_json_is_not_kept(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("content/content.json", "{}")
    files = files_of(with_practice(tmp_path / "a"))
    swap_stored(files, buffer.getvalue())
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text for text in left_out(result))


def test_a_file_over_the_limit_is_refused_by_the_size_the_listing_gives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    monkeypatch.setattr(archive_module, "MAX_H5P_BYTES", 100)
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text and "MB" in text for text in left_out(result))


def test_an_activity_with_no_file_in_the_listing_is_not_imported(
    tmp_path: Path,
) -> None:
    files = files_of(with_practice(tmp_path / "a"))

    def empty(root: ET.Element) -> None:
        for item in list(root):
            root.remove(item)

    edit_xml(files, "files.xml", empty)
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text for text in left_out(result))


def test_a_backup_with_no_files_xml_leaves_the_activity_out(tmp_path: Path) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    del files["files.xml"]
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text for text in left_out(result))


def test_nothing_from_the_zip_is_ever_unpacked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check lists the zip's names; it never extracts anything (a zip bomb costs nothing)."""

    def refuse(*_: object, **__: object) -> None:
        raise AssertionError("the .h5p was unpacked")

    monkeypatch.setattr(zipfile.ZipFile, "extract", refuse)
    monkeypatch.setattr(zipfile.ZipFile, "extractall", refuse)
    monkeypatch.setattr(zipfile.ZipFile, "read", refuse)
    assert import_mbz(pack(tmp_path, files_of(with_practice(tmp_path / "a")))).ok


# --- one stored file, many activities (review of #726) ------------------------------------------

SHARED = 400_000  # about this many bytes in the one `.h5p` that four activities share


def shared_backup(tmp_path: Path) -> Path:
    """A backup that stores one ~400 KB `.h5p` once and has four activities that name it."""
    files = files_of(many_practice(tmp_path / "a", big_h5p(SHARED), 4))
    assert len([name for name in files if name.startswith("files/")]) == 1
    assert (
        sum(len(data) for data in files.values()) < 1_000_000
    )  # the input is well inside the limit
    return pack(tmp_path, files)


def test_activities_that_share_a_stored_file_cannot_make_a_package_over_the_limit(
    tmp_path: Path,
) -> None:
    backup = shared_backup(tmp_path)
    with pytest.raises(ReverseRefused, match="practice"):
        import_mbz(backup, limits=Limits(max_unpacked_bytes=1_000_000))


def test_the_limit_is_on_the_total_not_on_one_file(tmp_path: Path) -> None:
    backup = shared_backup(tmp_path)
    result = import_mbz(backup, limits=Limits(max_unpacked_bytes=2_000_000))
    assert len(result.binary_files) == 4
    one = len(big_h5p(SHARED))
    assert sum(len(data) for data in result.binary_files.values()) == 4 * one


def test_the_refusal_says_the_size_the_limit_and_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(ReverseRefused) as refused:
        import_mbz(shared_backup(tmp_path), limits=Limits(max_unpacked_bytes=1_000_000))
    text = refused.value.message
    assert "backup.mbz" in text and "nothing was written" in text.lower()
    assert "wk-01-practice" not in text  # no item's name or text is in it


def test_the_command_line_refuses_it_and_writes_no_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from studio.cli import main

    backup = shared_backup(tmp_path)
    monkeypatch.setenv("STUDIO_MAX_UNZIPPED_MB", "1")
    target = tmp_path / "out"
    assert main(["import-mbz", str(backup), "--output", str(target)]) != 0
    assert not target.exists()
    shown = capsys.readouterr()
    assert "practice" in shown.out + shown.err
    assert (
        main(["import-mbz", str(backup), "--dry-run"]) != 0
    )  # reading alone refuses it too


def test_a_listed_size_that_is_not_the_files_size_leaves_the_activity_out(
    tmp_path: Path,
) -> None:
    files = files_of(with_practice(tmp_path / "a"))

    def wrong_size(root: ET.Element) -> None:
        for item in root.findall("file"):
            if item.findtext("filename") == FILE_NAME:
                item.find("filesize").text = str(  # type: ignore[union-attr]
                    int(item.findtext("filesize") or 0) + 1
                )

    edit_xml(files, "files.xml", wrong_size)
    result = import_mbz(pack(tmp_path, files))
    assert result.binary_files == {}
    assert any(IDNUMBER in text and "size" in text for text in left_out(result))


# --- the archive reader ------------------------------------------------------------------------


def test_only_the_wanted_stored_files_are_read(tmp_path: Path) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    name = stored(files)
    path = pack(tmp_path, files)
    assert read_stored_files(path, Limits(), {name}) == {name: files[name]}
    assert read_stored_files(path, Limits(), {"files/00/" + "0" * 40}) == {}
    assert read_stored_files(path, Limits(), set()) == {}


def test_the_stored_file_pass_keeps_the_limits_of_the_first_pass(
    tmp_path: Path,
) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    swap_stored(
        files, bytes(range(256)) * 6000
    )  # 1.5 MB that stays 1.5 MB when unpacked
    name = stored(files)
    path = pack(tmp_path, files)
    assert len(files) < 150  # so the entry count is not what stops the read below
    with pytest.raises(ReverseRefused, match="too large|larger|limit|MB"):
        read_stored_files(
            path, Limits(max_unpacked_bytes=1024, max_entries=200), {name}
        )
    with pytest.raises(ReverseRefused):
        read_stored_files(path, Limits(max_entries=2), {name})
    assert name in read_stored_files(path, Limits(), {name})


def test_a_member_over_the_limit_is_left_out_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = files_of(with_practice(tmp_path / "a"))
    name = stored(files)
    monkeypatch.setattr(archive_module, "MAX_H5P_BYTES", 100)
    assert read_stored_files(pack(tmp_path, files), Limits(), {name}) == {}


def test_the_stored_file_pass_runs_only_when_there_is_an_h5p_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []
    real = archive_module.read_stored_files

    def spy(*args: Any, **kwargs: Any) -> dict[str, bytes]:
        calls.append(args)
        return real(*args, **kwargs)

    import studio.reverse.importer as importer

    monkeypatch.setattr(importer, "read_stored_files", spy)
    plain = Path(__file__).parents[3] / "testdata" / "b8-2-sample-course" / "package"
    import_mbz(pack(tmp_path, files_of(plain)))
    assert calls == []
    import_mbz(pack(tmp_path, files_of(with_practice(tmp_path / "a"))))
    assert len(calls) == 1


# --- the command line and the queue ------------------------------------------------------------


def test_the_command_line_writes_the_file_as_bytes_and_lists_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from studio.cli import main

    data = practice_bytes("What is 5 + 5?")
    backup = pack(tmp_path, files_of(with_practice(tmp_path / "a", data)))
    assert main(["import-mbz", str(backup), "--dry-run"]) == 0
    assert PATH in capsys.readouterr().out
    target = tmp_path / "out"
    assert main(["import-mbz", str(backup), "--output", str(target)]) == 0
    assert (target / PATH).read_bytes() == data
    assert main(["validate", str(target)]) == 0


def test_the_queue_writes_the_file_into_the_package_folder(tmp_path: Path) -> None:
    from studio.import_queue import write_package

    data = practice_bytes("What is 6 + 6?")
    result = import_mbz(pack(tmp_path, files_of(with_practice(tmp_path / "a", data))))
    folder = tmp_path / "package"
    write_package(result, folder, "")
    assert (folder / PATH).read_bytes() == data
    assert (folder / "course.yaml").is_file()

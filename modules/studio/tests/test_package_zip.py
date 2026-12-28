"""Zip import and export of a course package (PRD FR-S-02, SEC-05; Studio design §2, §10).

Only the B8.2 sample course and small files made here: test data, no real course content.
"""

import stat
import time
import zipfile
from pathlib import Path

import pytest

from studio import package_zip
from studio.package_zip import (
    Limits,
    ZipRefused,
    export_zip,
    import_zip,
    unpack_zip,
)

SAMPLE = Path(__file__).resolve().parents[3] / "testdata/b8-2-sample-course/package"
COURSE = (SAMPLE / "course.yaml").read_bytes()


def files(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def make_zip(tmp_path: Path, entries: dict[str, bytes], name: str = "in.zip") -> Path:
    archive = tmp_path / name
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for entry, data in entries.items():
            info = zipfile.ZipInfo(entry)
            info.filename = entry  # as written: Windows would turn "\" into "/"
            info.compress_type = zipfile.ZIP_DEFLATED
            handle.writestr(info, data)
    return archive


def refused(tmp_path: Path, archive: Path, limits: Limits = Limits()) -> str:
    """The refusal code, after checking that nothing was left behind."""
    before = set(tmp_path.rglob("*"))
    with pytest.raises(ZipRefused) as caught:
        import_zip(archive, tmp_path / "out", limits=limits)
    assert set(tmp_path.rglob("*")) == before
    assert str(caught.value)
    return caught.value.code


def test_the_sample_course_survives_export_and_import(tmp_path: Path) -> None:
    export_zip(SAMPLE, tmp_path / "course.zip")
    report = import_zip(tmp_path / "course.zip", tmp_path / "out")
    assert report.ok
    assert files(tmp_path / "out") == files(SAMPLE)


def test_the_same_folder_gives_the_same_bytes(tmp_path: Path) -> None:
    copy = tmp_path / "copy"
    for name, data in reversed(sorted(files(SAMPLE).items())):
        (copy / name).parent.mkdir(parents=True, exist_ok=True)
        (copy / name).write_bytes(data)  # new modification times, other order
    export_zip(SAMPLE, tmp_path / "a.zip")
    export_zip(copy, tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    with zipfile.ZipFile(tmp_path / "a.zip") as handle:
        assert handle.namelist() == sorted(files(SAMPLE))


def test_git_and_system_files_are_left_out_both_ways(tmp_path: Path) -> None:
    extra = {".git/config": b"x", "__MACOSX/._a": b"x", "weeks/.DS_Store": b"x"}
    archive = make_zip(tmp_path, {"course.yaml": COURSE, **extra})
    import_zip(archive, tmp_path / "out")
    assert list(files(tmp_path / "out")) == ["course.yaml"]
    for name, data in extra.items():
        (tmp_path / "out" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "out" / name).write_bytes(data)
    export_zip(tmp_path / "out", tmp_path / "again.zip")
    with zipfile.ZipFile(tmp_path / "again.zip") as handle:
        assert handle.namelist() == ["course.yaml"]


def test_one_folder_around_the_package_is_accepted(tmp_path: Path) -> None:
    entries = {f"my course/{name}": data for name, data in files(SAMPLE).items()}
    assert import_zip(make_zip(tmp_path, entries), tmp_path / "out").ok
    assert files(tmp_path / "out") == files(SAMPLE)


def test_a_package_with_errors_is_imported_and_reported(tmp_path: Path) -> None:
    report = import_zip(make_zip(tmp_path, {"course.yaml": COURSE}), tmp_path / "out")
    assert not report.ok  # the body files are missing
    assert (tmp_path / "out" / "course.yaml").is_file()


def test_an_empty_target_folder_is_used(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    import_zip(make_zip(tmp_path, {"course.yaml": COURSE}), tmp_path / "out")
    assert (tmp_path / "out" / "course.yaml").is_file()


def test_a_target_with_files_is_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "keep.md").write_text("mine", encoding="utf-8")
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    assert refused(tmp_path, archive) == "target_not_empty"


@pytest.mark.parametrize(
    "name",
    [
        "../escape.md",
        "weeks/../../escape.md",
        "/etc/escape.md",
        "C:/escape.md",
        "weeks\\escape.md",
        "a//b.md",
        "./a.md",
        "NUL",
        "weeks/con.md",
        "trailing./a.md",
        "line\nbreak.md",
    ],
)
def test_an_unsafe_entry_name_is_refused(tmp_path: Path, name: str) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, name: b"x"})
    assert refused(tmp_path, archive) == "unsafe_entry"


def test_a_symbolic_link_entry_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    with zipfile.ZipFile(archive, "a") as handle:
        link = zipfile.ZipInfo("link.md")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        handle.writestr(link, "/etc/passwd")
    assert refused(tmp_path, archive) == "unsafe_entry"


def test_an_encrypted_entry_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    data = bytearray(archive.read_bytes())
    data[data.index(b"PK\x01\x02") + 8] |= 1  # the "encrypted" flag
    archive.write_bytes(data)
    assert refused(tmp_path, archive) == "encrypted"


@pytest.mark.parametrize(
    "extra",
    [("Weeks/a.md", "weeks/A.md"), ("a", "a/b.md"), ("a/b.md", "A")],
)
def test_names_that_cannot_both_be_files_are_refused(
    tmp_path: Path, extra: tuple[str, str]
) -> None:
    entries = {"course.yaml": COURSE, extra[0]: b"1", extra[1]: b"2"}
    assert refused(tmp_path, make_zip(tmp_path, entries)) == "duplicate_entry"


def test_too_many_files_are_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "a.md": b"1"})
    assert refused(tmp_path, archive, Limits(max_entries=1)) == "too_many_entries"


def test_a_zip_that_unpacks_too_large_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "big": b"0" * 100_000})
    limits = Limits(max_unzipped_bytes=50_000)
    assert refused(tmp_path, archive, limits) == "unzipped_too_large"


def test_a_zip_that_understates_a_size_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "big": b"0" * 100_000})
    data = bytearray(archive.read_bytes())
    entry = data.rindex(b"PK\x01\x02")
    data[entry + 24 : entry + 28] = (10).to_bytes(4, "little")  # declared size
    archive.write_bytes(data)
    assert refused(tmp_path, archive, Limits(max_unzipped_bytes=50_000)) == "damaged"


def test_a_large_upload_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    assert refused(tmp_path, archive, Limits(max_upload_bytes=10)) == "upload_too_large"


def test_a_file_that_is_not_a_zip_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "course.zip"
    archive.write_bytes(b"schema: learnops.course/v1\n")
    assert refused(tmp_path, archive) == "not_a_zip"


def test_another_compression_method_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "in.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_BZIP2) as handle:
        handle.writestr("course.yaml", COURSE)
    assert refused(tmp_path, archive) == "unsupported_compression"


@pytest.mark.parametrize(
    "entries",
    [{}, {"notes.md": b"x"}, {"a/course.yaml": b"x", "b/other.md": b"x"}],
)
def test_a_zip_without_course_yaml_is_refused(
    tmp_path: Path, entries: dict[str, bytes]
) -> None:
    assert refused(tmp_path, make_zip(tmp_path, entries)) == "no_course_yaml"


def export_refused(tmp_path: Path, folder: Path, limits: Limits = Limits()) -> str:
    with pytest.raises(ZipRefused) as caught:
        export_zip(folder, tmp_path / "out.zip", limits=limits)
    assert not list(tmp_path.glob("out.zip*"))
    return caught.value.code


def test_a_folder_without_course_yaml_is_not_exported(tmp_path: Path) -> None:
    (tmp_path / "folder").mkdir()
    assert export_refused(tmp_path, tmp_path / "folder") == "no_course_yaml"


def test_an_export_that_could_not_be_imported_is_refused(tmp_path: Path) -> None:
    limits = Limits(max_entries=2)
    assert export_refused(tmp_path, SAMPLE, limits) == "too_many_entries"
    limits = Limits(max_upload_bytes=10)
    assert export_refused(tmp_path, SAMPLE, limits) == "upload_too_large"


def test_a_link_in_the_folder_is_not_exported(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "course.yaml").write_bytes(COURSE)
    (tmp_path / "secret.txt").write_text("outside", encoding="utf-8")
    try:
        (folder / "link.md").symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("this system does not allow creating symbolic links")
    assert export_refused(tmp_path, folder) == "unsafe_entry"


def test_the_zip_is_not_written_inside_the_folder_it_packs(tmp_path: Path) -> None:
    (tmp_path / "course.yaml").write_bytes(COURSE)
    assert export_refused(tmp_path, tmp_path) == "archive_inside_folder"


@pytest.mark.parametrize("flag", [0x20, 0x40])  # patched data, strong encryption
def test_a_zip_feature_that_cannot_be_read_is_refused(
    tmp_path: Path, flag: int
) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    data = bytearray(archive.read_bytes())
    data[data.index(b"PK\x01\x02") + 8] |= flag
    data[6] |= flag  # the same flag in the entry's own header
    archive.write_bytes(data)
    assert refused(tmp_path, archive) == "damaged"


def test_a_name_that_is_not_the_text_it_claims_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "é.md": b"x"})
    archive.write_bytes(archive.read_bytes().replace("é".encode(), b"\xff\xfe"))
    assert refused(tmp_path, archive) == "not_a_zip"


@pytest.mark.parametrize("folders", [30, 1500, 3000, 30000])
def test_a_deeply_nested_name_is_refused_quickly(tmp_path: Path, folders: int) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "a/" * folders + "f": b"x"})
    started = time.monotonic()
    assert refused(tmp_path, archive) == "path_too_long"
    assert time.monotonic() - started < 2


def test_a_long_name_is_refused(tmp_path: Path) -> None:
    name = "/".join(["x" * 200] * 6)  # six levels, 1205 characters
    archive = make_zip(tmp_path, {"course.yaml": COURSE, name: b"x"})
    assert refused(tmp_path, archive) == "path_too_long"


def test_the_limits_on_depth_and_length_can_be_set(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "a/b/c.md": b"x"})
    assert refused(tmp_path, archive, Limits(max_depth=2)) == "path_too_long"
    assert refused(tmp_path, archive, Limits(max_path_bytes=5)) == "path_too_long"
    import_zip(archive, tmp_path / "ok", limits=Limits(max_depth=3, max_path_bytes=11))


def test_a_folder_nested_too_deeply_is_not_exported(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    deep = folder.joinpath(*["d"] * 21)
    deep.mkdir(parents=True)
    (folder / "course.yaml").write_bytes(COURSE)
    (deep / "f.md").write_bytes(b"x")
    assert export_refused(tmp_path, folder) == "path_too_long"


def test_a_file_name_that_is_not_utf8_is_refused_on_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "course.yaml").write_bytes(COURSE)
    # A name Linux can hold but UTF-8 cannot: the byte 0xFF as Python spells it (surrogateescape).
    bad = b"bad\xff.md".decode("utf-8", "surrogateescape")
    found = {"course.yaml": folder / "course.yaml", bad: folder / "course.yaml"}
    monkeypatch.setattr(package_zip, "_folder_files", lambda _root: found)
    assert export_refused(tmp_path, folder) == "unsafe_entry"


# --- unpack_zip: the same unpacking and the same refusals, without the B1 check (design item 36) ----------


def test_unpack_zip_gives_the_same_files_as_import_zip(tmp_path: Path) -> None:
    export_zip(SAMPLE, tmp_path / "course.zip")
    assert unpack_zip(tmp_path / "course.zip", tmp_path / "out") is None
    assert files(tmp_path / "out") == files(SAMPLE)


def test_unpack_zip_does_not_validate_so_a_package_in_progress_is_unpacked(
    tmp_path: Path,
) -> None:
    archive = make_zip(tmp_path, {"course.yaml": b"this: is\nnot: a valid course\n"})
    unpack_zip(archive, tmp_path / "out")
    assert files(tmp_path / "out") == {
        "course.yaml": b"this: is\nnot: a valid course\n"
    }
    assert not import_zip(
        archive, tmp_path / "other"
    ).ok  # the check is still there for the others


@pytest.mark.parametrize(
    ("entries", "code"),
    [
        ({"weeks/a.md": b"x"}, "no_course_yaml"),
        ({"course.yaml": COURSE, "../escape.md": b"x"}, "unsafe_entry"),
        ({"course.yaml": COURSE, "a.md": b"x", "b.md": b"x"}, "too_many_entries"),
    ],
)
def test_unpack_zip_refuses_what_import_zip_refuses_and_leaves_nothing(
    tmp_path: Path, entries: dict[str, bytes], code: str
) -> None:
    archive = make_zip(tmp_path, entries)
    before = set(tmp_path.rglob("*"))
    with pytest.raises(ZipRefused) as caught:
        unpack_zip(archive, tmp_path / "out", limits=Limits(max_entries=2))
    assert caught.value.code == code
    assert set(tmp_path.rglob("*")) == before


def test_unpack_zip_refuses_a_file_that_is_not_a_zip_and_a_target_with_files(
    tmp_path: Path,
) -> None:
    (tmp_path / "bad.zip").write_bytes(b"not a zip")
    with pytest.raises(ZipRefused) as caught:
        unpack_zip(tmp_path / "bad.zip", tmp_path / "out")
    assert caught.value.code == "not_a_zip"
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "keep.md").write_text("mine", encoding="utf-8")
    with pytest.raises(ZipRefused) as caught:
        unpack_zip(make_zip(tmp_path, {"course.yaml": COURSE}), tmp_path / "full")
    assert caught.value.code == "target_not_empty"

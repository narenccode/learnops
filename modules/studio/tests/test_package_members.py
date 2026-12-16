"""FR-S-05: reading single files out of a stored zip (design section 6, preview).

The preview shows one week, so it must not unpack a whole package (up to 200 MB) on every click.
`open_package` checks the whole zip as `import_zip` does, then reads only the files asked for.
Only the B8.2 sample course and small files made here: test data, no real course content.
"""

import zipfile
from pathlib import Path

import pytest

from studio.package_zip import Limits, ZipRefused, export_zip, open_package

SAMPLE = Path(__file__).resolve().parents[3] / "testdata/b8-2-sample-course/package"
COURSE = (SAMPLE / "course.yaml").read_bytes()


def make_zip(tmp_path: Path, entries: dict[str, bytes], name: str = "in.zip") -> Path:
    archive = tmp_path / name
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for entry, data in entries.items():
            info = zipfile.ZipInfo(entry)
            info.filename = entry
            info.compress_type = zipfile.ZIP_DEFLATED
            handle.writestr(info, data)
    return archive


def test_a_member_of_the_sample_course_is_read(tmp_path: Path) -> None:
    export_zip(SAMPLE, tmp_path / "course.zip")
    with open_package(tmp_path / "course.zip") as package:
        assert package.has("course.yaml")
        assert package.read("course.yaml") == COURSE
        assert (
            package.read("weeks/01-guide.md")
            == (SAMPLE / "weeks/01-guide.md").read_bytes()
        )


def test_nothing_is_unpacked_to_disk(tmp_path: Path) -> None:
    export_zip(SAMPLE, tmp_path / "course.zip")
    before = set(tmp_path.rglob("*"))
    with open_package(tmp_path / "course.zip") as package:
        package.read("course.yaml")
    assert set(tmp_path.rglob("*")) == before


def test_one_folder_around_the_package_is_not_part_of_the_names(
    tmp_path: Path,
) -> None:
    archive = make_zip(
        tmp_path, {"pkg/course.yaml": COURSE, "pkg/weeks/a.md": b"# Hello"}
    )
    with open_package(archive) as package:
        assert package.has("weeks/a.md")
        assert package.read("weeks/a.md") == b"# Hello"
        assert not package.has("pkg/weeks/a.md")


def test_a_name_that_is_not_in_the_package_is_not_there(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    with open_package(archive) as package:
        assert not package.has("weeks/missing.md")
        assert not package.has("")
        assert not package.has("../course.yaml")


def test_reading_a_name_that_is_not_there_says_so(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    with open_package(archive) as package:
        with pytest.raises(ZipRefused) as caught:
            package.read("weeks/missing.md")
    assert caught.value.code == "member_missing"
    assert "weeks/missing.md" in str(caught.value)


def test_a_member_over_the_size_cap_is_refused_without_reading_it(
    tmp_path: Path,
) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "big.md": b"x" * 5000})
    with open_package(archive) as package:
        with pytest.raises(ZipRefused) as caught:
            package.read("big.md", max_bytes=1000)
        assert package.read("course.yaml", max_bytes=1000 + len(COURSE))
    assert caught.value.code == "member_too_large"
    assert "1000 bytes" in str(caught.value)


def test_a_zip_that_import_would_refuse_is_refused_at_once(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "../evil.md": b"no"})
    with pytest.raises(ZipRefused) as caught:
        open_package(archive).__enter__()
    assert caught.value.code == "unsafe_entry"


def test_a_file_that_is_not_a_zip_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "not.zip"
    archive.write_bytes(b"this is not a zip")
    with pytest.raises(ZipRefused) as caught:
        open_package(archive).__enter__()
    assert caught.value.code == "not_a_zip"


def test_a_zip_without_course_yaml_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"weeks/a.md": b"# Hello"})
    with pytest.raises(ZipRefused) as caught:
        open_package(archive).__enter__()
    assert caught.value.code == "no_course_yaml"


def test_a_large_upload_is_refused_by_the_same_limits(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE})
    with pytest.raises(ZipRefused) as caught:
        open_package(archive, limits=Limits(max_upload_bytes=10)).__enter__()
    assert caught.value.code == "upload_too_large"


def test_a_damaged_member_is_refused(tmp_path: Path) -> None:
    archive = make_zip(tmp_path, {"course.yaml": COURSE, "a.md": b"hello " * 400})
    raw = bytearray(archive.read_bytes())
    at = raw.find(b"a.md") + len("a.md")  # the start of the compressed data
    for position in range(at, at + 20):
        raw[position] ^= 0xFF
    archive.write_bytes(bytes(raw))
    with open_package(archive) as package:
        with pytest.raises(ZipRefused) as caught:
            package.read("a.md")
    assert caught.value.code == "damaged"

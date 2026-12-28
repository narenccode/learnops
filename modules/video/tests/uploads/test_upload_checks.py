"""FR-V-01 (part): size, type and content checks. The file heads are written by hand."""

import pytest

from video.uploads.checks import (
    SettingError,
    UploadLimits,
    UploadRefused,
    check_content,
    check_declared,
)

LIMITS = UploadLimits()
MP4 = b"\x00\x00\x00\x20ftypisom" + bytes(20)
MOV_OLD = b"\x00\x00\x00\x08wide" + bytes(20)
MKV = b"\x1a\x45\xdf\xa3\x9f\x42\x82\x88matroska" + bytes(20)
WEBM = b"\x1a\x45\xdf\xa3\x9f\x42\x82\x84webm" + bytes(20)


@pytest.mark.parametrize(
    ("name", "extension"),
    [("a.mp4", "mp4"), ("A B.MOV", "mov"), ("x.y.mkv", "mkv"), ("v.webm", "webm")],
)
def test_the_four_types_are_accepted(name: str, extension: str) -> None:
    assert check_declared(name, 1, LIMITS) == extension


@pytest.mark.parametrize(
    ("name", "size"),
    [
        ("a.avi", 1),
        ("mp4", 1),
        ("a.mp4.exe", 1),
        (".mp4", 1),
        ("a.mp4", 0),
        ("a.mp4", -1),
        ("a.mp4", 4 * 1024**3 + 1),
    ],
)
def test_a_wrong_name_or_size_is_refused(name: str, size: int) -> None:
    with pytest.raises(UploadRefused):
        check_declared(name, size, LIMITS)


@pytest.mark.parametrize("role", ["camera", "screen"])
def test_a_camera_or_screen_video_must_be_an_mp4(role: str) -> None:
    assert check_declared("a.MP4", 1, LIMITS, role) == "mp4"
    for name in ("a.mov", "a.mkv", "a.webm"):
        with pytest.raises(UploadRefused, match="mp4"):
            check_declared(name, 1, LIMITS, role)


def test_the_lecture_still_takes_all_four_types_when_no_role_is_given() -> None:
    for name in ("a.mp4", "a.mov", "a.mkv", "a.webm"):
        assert check_declared(name, 1, LIMITS) == name.rsplit(".")[1]
        assert check_declared(name, 1, LIMITS, "main") == name.rsplit(".")[1]


def test_four_gigabytes_is_the_last_accepted_size() -> None:
    assert check_declared("a.mp4", 4 * 1024**3, LIMITS) == "mp4"


@pytest.mark.parametrize(
    ("extension", "head"),
    [
        ("mp4", MP4),
        ("mov", MP4),
        ("mov", MOV_OLD),
        ("mkv", MKV),
        ("mkv", WEBM),
        ("webm", WEBM),
    ],
)
def test_matching_content_is_accepted(extension: str, head: bytes) -> None:
    check_content(extension, head)


@pytest.mark.parametrize(
    ("extension", "head"),
    [
        ("mp4", MKV),
        ("mp4", b"MZ" + bytes(20)),
        ("mp4", b""),
        ("webm", MKV),
        ("mkv", MP4),
        ("mov", b"<html></html>"),
        ("exe", MP4),
    ],
)
def test_content_that_is_not_the_named_container_is_refused(
    extension: str, head: bytes
) -> None:
    with pytest.raises(UploadRefused):
        check_content(extension, head)


def test_the_defaults_fit_the_proxy() -> None:
    limits = UploadLimits.from_env({})
    assert limits == LIMITS and limits.chunk_bytes == 90 * 1024**2 < 100_000_000


def test_the_settings_can_be_lowered() -> None:
    limits = UploadLimits.from_env(
        {"VIDEO_MAX_UPLOAD_BYTES": "1000", "UPLOAD_CHUNK_MB": "5"}
    )
    assert (limits.max_bytes, limits.chunk_bytes) == (1000, 5 * 1024**2)


@pytest.mark.parametrize(
    "env",
    [
        {"UPLOAD_CHUNK_MB": "96"},
        {"UPLOAD_CHUNK_MB": "0"},
        {"UPLOAD_CHUNK_MB": "x"},
        {"VIDEO_MAX_UPLOAD_BYTES": str(4 * 1024**3 + 1)},
    ],
)
def test_a_setting_outside_its_range_is_refused(env: dict[str, str]) -> None:
    with pytest.raises(SettingError):
        UploadLimits.from_env(env)


def _box(kind: bytes) -> bytes:
    return b"\x00\x00\x00\x08" + kind + bytes(20)


@pytest.mark.parametrize("kind", [b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"])
def test_a_mov_may_start_with_any_quicktime_box(kind: bytes) -> None:
    check_content("mov", _box(kind))


@pytest.mark.parametrize(
    "head", [_box(b"abcd"), _box(b"MOOV"), MKV, b"moov" + bytes(20), b""]
)
def test_a_mov_with_any_other_start_is_refused(head: bytes) -> None:
    with pytest.raises(UploadRefused):
        check_content("mov", head)


@pytest.mark.parametrize(
    ("limit", "shown"),
    [
        (4 * 1024**3, "4 GB."),
        (1536 * 1024**2, "1.5 GB."),
        (500 * 1024**2, "500 MB."),
        (1000, "1000 bytes."),
    ],
)
def test_the_size_limit_is_shown_in_readable_units(limit: int, shown: str) -> None:
    with pytest.raises(UploadRefused, match=shown.replace(".", r"\.")):
        check_declared("a.mp4", limit + 1, UploadLimits(max_bytes=limit))


@pytest.mark.parametrize("brand", [b"qt  ", b"isom", b"mp42"])
def test_a_mov_is_accepted_with_a_quicktime_or_an_mp4_brand(brand: bytes) -> None:
    check_content("mov", b"\x00\x00\x00\x20ftyp" + brand + bytes(20))

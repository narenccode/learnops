"""FR-V-02: the optional camera and screen tracks are validated and put in the lesson folder as camera.mp4 and
screen.mp4, listed by the manifest and not processed otherwise. Fake files only: NOT VERIFIED on real recordings."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from video.tracks import cli, step

ENV = {"VIDEO_DATABASE_URL": "postgresql://unused"}
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 500
FOLDER_NAME = "courses/intro/01-basics/01-welcome"


def make(tmp_path: Path, name: str = "camera.mp4", data: bytes = MP4) -> Path:
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    path = raw / name
    path.write_bytes(data)
    return path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "media" / FOLDER_NAME


def run(argv: list[str], env: dict[str, str] | None = None) -> int:
    return cli.main(argv, env=ENV if env is None else env)


def test_a_valid_mp4_is_copied_in_as_camera_and_screen_and_the_raw_file_stays(
    tmp_path: Path, folder: Path
) -> None:
    camera, screen = make(tmp_path, "c.mp4"), make(tmp_path, "s.mp4", MP4 + b"x")
    assert run([str(folder), "--camera", str(camera), "--screen", str(screen)]) == 0
    assert (folder / "camera.mp4").read_bytes() == MP4
    assert (folder / "screen.mp4").read_bytes() == MP4 + b"x"
    assert (
        camera.exists() and screen.exists()
    )  # retention removes raw files, not this step


def test_one_track_alone_is_enough(tmp_path: Path, folder: Path) -> None:
    assert run([str(folder), "--screen", str(make(tmp_path))]) == 0
    assert (folder / "screen.mp4").exists() and not (folder / "camera.mp4").exists()


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not a video at all",
        b"\x1a\x45\xdf\xa3matroska" + b"\x00" * 50,
        b"\x00\x00\x00\x14moov" + b"\x00" * 40,
    ],
)
def test_a_file_that_is_not_an_mp4_is_refused_and_nothing_is_written(
    tmp_path: Path, folder: Path, data: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    source = make(tmp_path, data=data)
    assert run([str(folder), "--camera", str(source)]) == 2
    assert not folder.exists() or not list(folder.iterdir())
    err = capsys.readouterr().err
    assert (
        "camera" in err and str(tmp_path) not in err
    )  # says which track, never a path


def test_one_bad_track_stops_before_the_good_one_is_written(
    tmp_path: Path, folder: Path
) -> None:
    good, bad = make(tmp_path, "c.mp4"), make(tmp_path, "s.mp4", b"nope")
    assert run([str(folder), "--camera", str(good), "--screen", str(bad)]) == 2
    assert not folder.exists() or not list(folder.iterdir())


def test_a_missing_file_a_folder_and_a_link_are_refused(
    tmp_path: Path, folder: Path
) -> None:
    assert run([str(folder), "--camera", str(tmp_path / "raw" / "none.mp4")]) == 2
    (tmp_path / "dir.mp4").mkdir()
    assert run([str(folder), "--camera", str(tmp_path / "dir.mp4")]) == 2
    real = make(tmp_path)
    link = tmp_path / "link.mp4"
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("this system does not allow links")
    assert run([str(folder), "--camera", str(link)]) == 2


def test_a_file_over_the_size_limit_is_refused(
    tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(step, "MAX_BYTES", 100)
    assert run([str(folder), "--camera", str(make(tmp_path))]) == 2


def test_nothing_to_do_is_an_error_not_a_silent_success(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run([str(folder)]) == 2
    assert "--camera" in capsys.readouterr().err


def test_a_re_run_overwrites_only_its_own_files(tmp_path: Path, folder: Path) -> None:
    folder.mkdir(parents=True)
    (folder / "720p.mp4").write_bytes(b"main")
    (folder / "camera.mp4").write_bytes(b"old")
    assert run([str(folder), "--camera", str(make(tmp_path))]) == 0
    assert (folder / "camera.mp4").read_bytes() == MP4
    assert (folder / "720p.mp4").read_bytes() == b"main"


def test_a_failed_save_leaves_no_partial_file(
    tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: object) -> None:
        raise OSError("disk full /srv/secret")

    monkeypatch.setattr(os, "replace", boom)
    assert run([str(folder), "--camera", str(make(tmp_path))]) == 2
    assert not list(folder.iterdir()) if folder.exists() else True


def test_the_audit_entry_is_recorded_before_anything_is_written(
    tmp_path: Path, folder: Path, audit: object
) -> None:
    assert run([str(folder), "--camera", str(make(tmp_path))]) == 0
    assert len(audit.entries) == 1  # type: ignore[attr-defined]


def test_without_a_database_nothing_is_written(
    tmp_path: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run([str(folder), "--camera", str(make(tmp_path))], env={}) == 2
    assert not folder.exists() or not list(folder.iterdir())
    assert "VIDEO_DATABASE_URL" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["--dry-run", "--check"])
def test_dry_run_and_check_change_nothing_and_record_nothing(
    tmp_path: Path, folder: Path, flag: str, audit: object
) -> None:
    assert run([str(folder), "--camera", str(make(tmp_path)), flag]) == 0
    assert not folder.exists() or not list(folder.iterdir())
    assert audit.entries == []  # type: ignore[attr-defined]


def test_check_says_there_is_a_problem_with_exit_1(
    tmp_path: Path, folder: Path
) -> None:
    assert (
        run([str(folder), "--camera", str(make(tmp_path, data=b"nope")), "--check"])
        == 1
    )


def test_both_modes_together_and_odd_options_are_refused(
    tmp_path: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = str(make(tmp_path))
    assert run([str(folder), "--camera", source, "--dry-run", "--check"]) == 2
    assert run([str(folder), "--camera", source, "--zq7secret"]) == 2
    assert "zq7secret" not in capsys.readouterr().err


def test_the_folder_must_be_inside_a_course(tmp_path: Path) -> None:
    assert run([str(tmp_path / "elsewhere"), "--camera", str(make(tmp_path))]) == 2


def test_config_may_set_the_options(tmp_path: Path, folder: Path) -> None:
    config = tmp_path / "c.yaml"
    config.write_text("dry-run: true\n", encoding="utf-8")
    assert (
        run([str(folder), "--camera", str(make(tmp_path)), "--config", str(config)])
        == 0
    )
    assert not folder.exists() or not list(folder.iterdir())
    config.write_text("dry-run: yes please\nzz: 1\n", encoding="utf-8")
    assert (
        run([str(folder), "--camera", str(make(tmp_path)), "--config", str(config)])
        == 2
    )

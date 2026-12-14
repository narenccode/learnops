"""FR-V-03 command line: --dry-run, --check, --config, exit codes 0, 1 and 2 (OPS-05)."""

from pathlib import Path
from typing import Any

import pytest
from video.transcode import cli
from video.transcode.config import ConfigError, TranscodeSettings
from video.transcode.errors import TranscodeError

from fake_ffmpeg import FakeRunner, probe_json

ENV = {"FFMPEG_H264_ENCODER": "libx264", "VIDEO_DATABASE_URL": "postgresql://unused"}


def fake() -> FakeRunner:
    return FakeRunner(
        {
            "upload.mov": probe_json(),
            "720p.mp4": probe_json(width=1280, height=720),
            "poster.jpg": probe_json(),
        }
    )


def src(tmp_path: Path) -> Path:
    path = tmp_path / "upload.mov"
    path.write_bytes(b"s")
    return path


def test_run_writes_files_and_exits_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "lesson"
    code = cli.main([str(src(tmp_path)), str(out)], env=ENV, runner=fake())
    assert code == 0 and (out / "720p.mp4").exists()
    assert "720p.mp4" in capsys.readouterr().out


def test_dry_run_says_what_it_would_do_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "lesson"
    code = cli.main([str(src(tmp_path)), str(out), "--dry-run"], env=ENV, runner=fake())
    assert code == 0 and not out.exists()
    assert "would" in capsys.readouterr().out.lower()


def test_check_exits_1_when_outputs_are_missing_and_0_when_present(
    tmp_path: Path,
) -> None:
    out = tmp_path / "lesson"
    assert (
        cli.main([str(src(tmp_path)), str(out), "--check"], env=ENV, runner=fake()) == 1
    )
    cli.main([str(src(tmp_path)), str(out)], env=ENV, runner=fake())
    assert (
        cli.main([str(src(tmp_path)), str(out), "--check"], env=ENV, runner=fake()) == 0
    )
    assert not (out / "extra").exists()


def test_check_changes_nothing(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    cli.main([str(src(tmp_path)), str(out), "--check"], env=ENV, runner=fake())
    assert not out.exists()


def test_dry_run_and_check_together_exit_2(tmp_path: Path) -> None:
    assert (
        cli.main(
            [str(src(tmp_path)), str(tmp_path / "o"), "--dry-run", "--check"],
            env=ENV,
            runner=fake(),
        )
        == 2
    )


def test_missing_encoder_setting_exits_2_and_names_the_variable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main([str(src(tmp_path)), str(tmp_path / "o")], env={}, runner=fake())
    assert code == 2
    assert "FFMPEG_H264_ENCODER" in capsys.readouterr().err


def test_config_file_names_the_options(tmp_path: Path) -> None:
    source, out = src(tmp_path), tmp_path / "lesson"
    config = tmp_path / "t.yaml"
    config.write_text(
        f"source: '{source.as_posix()}'\nout-dir: '{out.as_posix()}'\ndry-run: true\n",
        encoding="utf-8",
    )
    assert cli.main(["--config", str(config)], env=ENV, runner=fake()) == 0
    assert not out.exists()


def test_the_command_line_wins_over_the_config_file(tmp_path: Path) -> None:
    source, out = src(tmp_path), tmp_path / "lesson"
    config = tmp_path / "t.yaml"
    config.write_text("out-dir: elsewhere\n", encoding="utf-8")
    args = [str(source), str(out), "--config", str(config)]
    assert cli.main(args, env=ENV, runner=fake()) == 0
    assert (out / "720p.mp4").exists()


@pytest.mark.parametrize(
    "content",
    [
        b"dry-run: true\ndry-run: false\n",  # the last value would switch the dry run off
        b"source: \xff\xfe\n",  # not UTF-8
        b"dry-run: !!bool s3cretvalue\n",  # the YAML loader itself fails
        b"check: !!timestamp s3cretvalue\n",
        b"s3cretvalue: true\n",  # a value pasted where a key goes
        b"FFMPEG_H264_ENCODER=s3cretvalue\n",  # the old NAME=value form
    ],
    ids=["repeated", "not-utf8", "bad-bool", "bad-timestamp", "unknown", "old-form"],
)
def test_a_hostile_config_file_changes_nothing_and_shows_nothing_from_it(
    tmp_path: Path, content: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "t.yaml"
    config.write_bytes(content)
    out = tmp_path / "lesson"
    args = [str(src(tmp_path)), str(out), "--config", str(config)]
    assert cli.main(args, env=ENV, runner=fake()) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "config" in output.err.lower()
    assert not out.exists()


def test_a_wrong_option_is_not_repeated(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--s3cretvalue"], env=ENV, runner=fake()) == 2
    assert "s3cretvalue" not in capsys.readouterr().err


def test_a_published_lesson_is_not_replaced(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    out.mkdir()
    (out / "lesson.json").write_bytes(b"{}")
    (out / "720p.mp4").write_bytes(b"old")
    for extra in ([], ["--dry-run"]):
        args = [str(src(tmp_path)), str(out), *extra]
        assert cli.main(args, env=ENV, runner=fake()) == 2
    assert (out / "720p.mp4").read_bytes() == b"old"


def test_failure_exits_2_with_a_message_and_no_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(
        [str(tmp_path / "nope.mov"), str(tmp_path / "o")], env=ENV, runner=fake()
    )
    err = capsys.readouterr().err
    assert code == 2 and "Traceback" not in err and str(tmp_path) not in err


def test_settings_read_the_flag_and_defaults() -> None:
    s = TranscodeSettings.from_env(
        {"FFMPEG_H264_ENCODER": "e", "FEATURE_LOWRES_360P": "TRUE"}
    )
    assert s.lowres_360p is True and s.ffmpeg == "ffmpeg" and s.ffprobe == "ffprobe"
    assert TranscodeSettings.from_env({"FFMPEG_H264_ENCODER": "e"}).lowres_360p is False


@pytest.mark.parametrize(
    "bad",
    [
        {"FFMPEG_H264_ENCODER": "e", "FEATURE_LOWRES_360P": "maybe"},
        {"FFMPEG_H264_ENCODER": "e", "FFMPEG_TIMEOUT_SECONDS": "0"},
        {"FFMPEG_H264_ENCODER": "e", "FFMPEG_TIMEOUT_SECONDS": "x"},
        {"FFMPEG_H264_ENCODER": "bad encoder;"},
    ],
)
def test_bad_settings_are_rejected(bad: dict[str, str]) -> None:
    with pytest.raises((ConfigError, TranscodeError)):
        TranscodeSettings.from_env(bad)


def test_a_run_into_a_lesson_folder_is_audited_with_its_slugs(
    tmp_path: Path, audit: Any
) -> None:
    out = tmp_path / "courses" / "intro" / "01-a" / "01-b"
    assert (
        cli.main([str(src(tmp_path)), str(out), "--dry-run"], env=ENV, runner=fake())
        == 0
    )
    assert audit.entries == []
    assert cli.main([str(src(tmp_path)), str(out)], env=ENV, runner=fake()) == 0
    (entry,) = audit.entries
    assert entry[1:3] == ("system:video-transcode", "transcode.start")
    assert any("intro" in str(value) for value in entry)


def test_without_a_database_nothing_is_transcoded(tmp_path: Path) -> None:
    env = {"FFMPEG_H264_ENCODER": "libx264"}
    runner = fake()
    assert (
        cli.main([str(src(tmp_path)), str(tmp_path / "o")], env=env, runner=runner) == 2
    )
    assert not (tmp_path / "o" / "720p.mp4").exists()

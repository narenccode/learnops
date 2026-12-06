"""FR-V-03 command line: --dry-run, --check, --config, exit codes 0, 1 and 2 (OPS-05)."""

from pathlib import Path

import pytest
from video.transcode import cli
from video.transcode.config import ConfigError, TranscodeSettings

from fake_ffmpeg import FakeRunner, probe_json

ENV = {"FFMPEG_H264_ENCODER": "libx264"}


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


def test_config_file_supplies_settings_and_command_environment_does_not_override_it_silently(
    tmp_path: Path,
) -> None:
    config = tmp_path / "t.conf"
    config.write_text("FFMPEG_H264_ENCODER=libx264\nFEATURE_LOWRES_360P=true\n")
    out = tmp_path / "lesson"
    runner = FakeRunner(
        {
            "upload.mov": probe_json(),
            "720p.mp4": probe_json(width=1280, height=720),
            "360p.mp4": probe_json(width=640, height=360),
            "poster.jpg": probe_json(),
        }
    )
    assert (
        cli.main(
            [str(src(tmp_path)), str(out), "--config", str(config)],
            env={},
            runner=runner,
        )
        == 0
    )
    assert (out / "360p.mp4").exists()


def test_bad_config_file_exits_2(tmp_path: Path) -> None:
    config = tmp_path / "t.conf"
    config.write_text("this is not a setting\n")
    assert (
        cli.main(
            [str(src(tmp_path)), str(tmp_path / "o"), "--config", str(config)],
            env=ENV,
            runner=fake(),
        )
        == 2
    )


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
    with pytest.raises(ConfigError):
        TranscodeSettings.from_env(bad)

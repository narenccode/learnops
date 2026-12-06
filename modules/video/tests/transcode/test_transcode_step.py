"""FR-V-03: the step writes 720p.mp4, optional 360p.mp4 and poster.jpg, atomically, and safely."""

from pathlib import Path

import pytest
from video.transcode.config import TranscodeSettings
from video.transcode.errors import TranscodeError
from video.transcode.step import run_transcode

from fake_ffmpeg import FakeRunner, probe_json


def settings(lowres: bool = False, encoder: str = "libx264") -> TranscodeSettings:
    return TranscodeSettings(
        ffmpeg="ffmpeg",
        ffprobe="ffprobe",
        encoder=encoder,
        lowres_360p=lowres,
        timeout_seconds=60,
    )


def source(tmp_path: Path) -> Path:
    path = tmp_path / "upload.mov"
    path.write_bytes(b"source")
    return path


def runner_for(**kw: object) -> FakeRunner:
    probes = {
        "upload.mov": probe_json(),
        "720p.mp4": probe_json(width=1280, height=720),
        "360p.mp4": probe_json(width=640, height=360),
        "poster.jpg": probe_json(),
    }
    return FakeRunner(probes, **kw)  # type: ignore[arg-type]


def names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def test_writes_720p_and_poster_by_default(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    result = run_transcode(runner_for(), settings(), source(tmp_path), out)
    assert names(out) == ["720p.mp4", "poster.jpg"]
    assert result.written == ("720p.mp4", "poster.jpg")


def test_writes_360p_only_when_flag_on(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    run_transcode(runner_for(), settings(lowres=True), source(tmp_path), out)
    assert names(out) == ["360p.mp4", "720p.mp4", "poster.jpg"]


def test_a_compliant_source_is_copied_not_re_encoded(tmp_path: Path) -> None:
    runner = FakeRunner(
        {
            "upload.mov": probe_json(width=1280, height=720),
            "720p.mp4": probe_json(width=1280, height=720),
            "poster.jpg": probe_json(),
        }
    )
    out = tmp_path / "lesson"
    run_transcode(runner, settings(), source(tmp_path), out)
    assert (out / "720p.mp4").read_bytes() == b"source"
    assert len(runner.encodes()) == 1  # only the poster


def test_leaves_no_temporary_folder_behind(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    run_transcode(runner_for(), settings(), source(tmp_path), out)
    assert not [p for p in tmp_path.rglob("*") if p.name.startswith(".tmp")]


def test_ffmpeg_failure_exposes_nothing_and_hides_paths(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    with pytest.raises(TranscodeError) as error:
        run_transcode(runner_for(fail_on="720p.mp4"), settings(), source(tmp_path), out)
    assert not out.exists() or names(out) == []
    assert str(tmp_path) not in str(error.value) and "boom" not in str(error.value)
    assert not [p for p in tmp_path.rglob("*") if p.name.startswith(".tmp")]


def test_failure_keeps_earlier_good_outputs(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    out.mkdir()
    (out / "720p.mp4").write_bytes(b"old")
    with pytest.raises(TranscodeError):
        run_transcode(
            runner_for(fail_on="poster.jpg"), settings(), source(tmp_path), out
        )
    assert (out / "720p.mp4").read_bytes() == b"old"


def test_an_empty_output_is_a_failure(tmp_path: Path) -> None:
    with pytest.raises(TranscodeError):
        run_transcode(
            runner_for(write_empty=True),
            settings(),
            source(tmp_path),
            tmp_path / "lesson",
        )


def test_output_that_is_not_720p_is_rejected(tmp_path: Path) -> None:
    runner = FakeRunner(
        {"upload.mov": probe_json(), "720p.mp4": probe_json(width=640, height=360)}
    )
    with pytest.raises(TranscodeError):
        run_transcode(runner, settings(), source(tmp_path), tmp_path / "lesson")


def test_rerun_overwrites_only_its_own_outputs(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    out.mkdir()
    (out / "captions.en.vtt").write_bytes(b"keep")
    (out / "360p.mp4").write_bytes(
        b"stale"
    )  # flag is off now: left alone, not made, not deleted
    run_transcode(runner_for(), settings(), source(tmp_path), out)
    run_transcode(runner_for(), settings(), source(tmp_path), out)
    assert (out / "captions.en.vtt").read_bytes() == b"keep"
    assert (out / "360p.mp4").read_bytes() == b"stale"
    assert (out / "720p.mp4").read_bytes() == b"fake-output"


def test_dry_run_runs_no_encode_and_writes_nothing(tmp_path: Path) -> None:
    runner = runner_for()
    out = tmp_path / "lesson"
    result = run_transcode(
        runner, settings(lowres=True), source(tmp_path), out, dry_run=True
    )
    assert runner.encodes() == [] and not out.exists()
    assert result.written == ("360p.mp4", "720p.mp4", "poster.jpg")
    assert result.dry_run is True


def test_missing_source_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(TranscodeError):
        run_transcode(
            runner_for(), settings(), tmp_path / "nope.mov", tmp_path / "lesson"
        )


def test_source_inside_output_folder_is_never_touched(tmp_path: Path) -> None:
    out = tmp_path / "lesson"
    out.mkdir()
    src = out / "upload.mov"
    src.write_bytes(b"source")
    run_transcode(runner_for(), settings(), src, out)
    assert src.read_bytes() == b"source"


def test_subprocess_runner_runs_a_program_and_reports_a_missing_one() -> None:
    import sys

    from video.transcode.runner import SubprocessRunner

    runner = SubprocessRunner(timeout_seconds=30)
    assert runner.run([sys.executable, "-c", "print('hi')"]).stdout.strip() == "hi"
    with pytest.raises(TranscodeError):
        runner.run(["definitely-not-a-program-xyz"])


def test_subprocess_runner_stops_a_program_that_runs_too_long() -> None:
    import sys

    from video.transcode.runner import SubprocessRunner

    with pytest.raises(TranscodeError):
        SubprocessRunner(timeout_seconds=1).run(
            [sys.executable, "-c", "import time; time.sleep(20)"]
        )

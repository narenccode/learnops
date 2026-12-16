"""FR-V-03 (part): the ffmpeg helper, i.e. the program runner and the ffprobe reader.

The parse_probe and SubprocessRunner tests are copied unchanged from draft PR #309. Everything that
uses the fake runner is NOT VERIFIED against a real ffmpeg (design Q10).
"""

from pathlib import Path

import pytest
from video.transcode import messages
from video.transcode.errors import TranscodeError
from video.transcode.limits import INPUT_LIMITS
from video.transcode.probe import MediaInfo, parse_probe, probe
from video.transcode.runner import SubprocessRunner

from fake_ffmpeg import FakeRunner, probe_json


def test_parse_probe_reads_codecs_size_and_duration() -> None:
    result = parse_probe(
        probe_json(width=1280, height=720, video="h264", audio="aac", duration=61.5)
    )
    assert result == MediaInfo(1280, 720, "h264", "aac", 61.5, "yuv420p", "1:1", 0)


def test_parse_probe_allows_no_audio() -> None:
    assert parse_probe(probe_json(audio=None)).audio_codec is None


def test_parse_probe_rejects_a_file_without_video() -> None:
    import pytest

    from video.transcode.errors import TranscodeError

    with pytest.raises(TranscodeError):
        parse_probe(
            '{"streams": [{"codec_type": "audio"}], "format": {"duration": "5"}}'
        )


def test_parse_probe_rejects_garbage() -> None:
    import pytest

    from video.transcode.errors import TranscodeError

    with pytest.raises(TranscodeError):
        parse_probe("not json")


def test_probe_runs_ffprobe_as_an_argument_list_and_reads_its_output() -> None:
    runner = FakeRunner({"in.mov": probe_json(width=1280, height=720)})
    info = probe(runner, "ffprobe", Path("in.mov"))
    assert (info.width, info.height) == (1280, 720)
    assert runner.commands == [
        [
            "ffprobe", "-v", "error", *INPUT_LIMITS, "-print_format", "json",
            "-show_streams", "-show_format", "in.mov",
        ]
    ]  # fmt: skip


def test_a_failed_ffprobe_is_a_safe_error_without_path_or_ffprobe_text(
    tmp_path: Path,
) -> None:
    runner = FakeRunner({})  # no probe for this name: the fake exits 1
    with pytest.raises(TranscodeError) as error:
        probe(runner, "ffprobe", tmp_path / "upload.mov")
    assert str(tmp_path) not in str(error.value)
    assert "no such probe" not in str(error.value)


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


@pytest.mark.parametrize("length", ["{}", '{"duration": "0"}'])
def test_parse_probe_rejects_a_video_without_a_length(length: str) -> None:
    streams = '[{"codec_type": "video", "codec_name": "h264", "width": 1, "height": 1}]'
    with pytest.raises(TranscodeError) as error:
        parse_probe(f'{{"streams": {streams}, "format": {length}}}')
    assert str(error.value) == messages.ERR_NO_DURATION


def test_subprocess_runner_refuses_an_empty_command() -> None:
    with pytest.raises(TranscodeError) as error:
        SubprocessRunner(timeout_seconds=30).run([])
    assert str(error.value) == messages.ERR_EMPTY_COMMAND


@pytest.mark.parametrize("seconds", [0, -1])
def test_subprocess_runner_refuses_a_time_limit_that_is_not_positive(
    seconds: int,
) -> None:
    with pytest.raises(TranscodeError) as error:
        SubprocessRunner(timeout_seconds=seconds)
    assert str(error.value) == messages.ERR_BAD_TIME_LIMIT

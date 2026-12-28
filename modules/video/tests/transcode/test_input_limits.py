"""FR-V-03 (the input limit): every ffmpeg and ffprobe call that reads an upload may only open a local
file in an MP4/MOV or Matroska/WebM container. ffmpeg can otherwise open a network address or a playlist
that points at one (the file reading is meant to be local only), so an uploaded file must not be able to
make the lab host fetch something (design section 9)."""

from pathlib import Path

import pytest
from video.captions.step import audio_command
from video.slides.step import command as slides_command
from video.transcode.ffmpeg import poster_command, remux_command, video_command
from video.transcode.limits import INPUT_LIMITS
from video.transcode.probe import MediaInfo, probe

from fake_ffmpeg import FakeRunner, probe_json

INFO = MediaInfo(1280, 720, "h264", "aac", 60.0, "yuv420p", "1:1", 0)
SOURCE = "/media/raw/upload.mov"


def test_the_limits_allow_only_local_files_and_the_three_container_families() -> None:
    assert INPUT_LIMITS == (
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm",
    )


COMMANDS = {
    "transcode": lambda: video_command(
        "ffmpeg", "libopenh264", INFO, SOURCE, "/out/720p.mp4", 720
    ),
    "remux": lambda: remux_command("ffmpeg", INFO, SOURCE, "/out/720p.mp4"),
    "poster": lambda: poster_command("ffmpeg", INFO, SOURCE, "/out/poster.jpg"),
    "audio": lambda: audio_command("ffmpeg", Path(SOURCE), Path("/out/a.wav")),
    "slides": lambda: slides_command("ffmpeg", Path(SOURCE), Path("/out"), 0.3),
}


@pytest.mark.parametrize("name", sorted(COMMANDS))
def test_every_ffmpeg_command_carries_the_limits_before_its_input(name: str) -> None:
    command = COMMANDS[name]()
    at = command.index("-i")
    start = command.index("-protocol_whitelist")
    assert tuple(command[start : start + 4]) == INPUT_LIMITS
    assert start + 4 <= at  # an input option must come before the -i it applies to
    assert Path(command[at + 1]) == Path(
        SOURCE
    )  # Windows writes the slashes the other way


def test_the_ffprobe_command_carries_the_limits_before_the_file() -> None:
    runner = FakeRunner({"upload.mov": probe_json()})
    probe(runner, "ffprobe", Path(SOURCE))
    command = runner.commands[0]
    start = command.index("-protocol_whitelist")
    assert tuple(command[start : start + 4]) == INPUT_LIMITS
    assert Path(command[-1]) == Path(SOURCE)


def test_the_limits_are_one_shared_constant_not_copies() -> None:
    root = Path(__file__).resolve().parents[2] / "video"
    for source in (
        root / "transcode/ffmpeg.py",
        root / "transcode/probe.py",
        root / "captions/step.py",
        root / "slides/step.py",
    ):
        text = source.read_text(encoding="utf-8")
        assert "INPUT_LIMITS" in text, source.name
        assert "mov,matroska,webm" not in text, source.name

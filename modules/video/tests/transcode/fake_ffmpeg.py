"""A fake ffmpeg and ffprobe runner. It never starts a program: it records the command it was
given and writes a small placeholder file where ffmpeg would write its output.

Everything tested with it is NOT VERIFIED against a real ffmpeg (PRD App-C; design Q10).
"""

import json
from collections.abc import Sequence
from pathlib import Path

from video.transcode.runner import RunResult


def probe_json(
    width: int = 1920,
    height: int = 1080,
    video: str = "h264",
    audio: str | None = "aac",
    duration: float = 600.0,
    pix_fmt: str = "yuv420p",
    sar: str | None = "1:1",
    rotation: int = 0,
) -> str:
    picture: dict[str, object] = {
        "codec_type": "video",
        "codec_name": video,
        "width": width,
        "height": height,
        "pix_fmt": pix_fmt,
    }
    if sar:
        picture["sample_aspect_ratio"] = sar
    if rotation:
        picture["side_data_list"] = [{"rotation": rotation}]
    streams: list[dict[str, object]] = [picture]
    if audio:
        streams.append({"codec_type": "audio", "codec_name": audio})
    return json.dumps({"streams": streams, "format": {"duration": str(duration)}})


class FakeRunner:
    """`probes` maps a file name to the JSON ffprobe would print; a name missing from it fails."""

    def __init__(
        self,
        probes: dict[str, str],
        fail_on: str | None = None,
        write_empty: bool = False,
    ) -> None:
        self.probes = probes
        self.fail_on = fail_on
        self.write_empty = write_empty
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str]) -> RunResult:
        args = list(command)
        self.commands.append(args)
        program = Path(args[0]).name
        target = Path(args[-1])
        if program.startswith("ffprobe"):
            name = target.name
            if name in self.probes:
                return RunResult(0, self.probes[name], "")
            return RunResult(1, "", "no such probe")
        if self.fail_on and target.name == self.fail_on:
            return RunResult(1, "", f"boom {target}")
        target.write_bytes(b"" if self.write_empty else b"fake-output")
        return RunResult(0, "", "")

    def encodes(self) -> list[list[str]]:
        return [c for c in self.commands if not Path(c[0]).name.startswith("ffprobe")]

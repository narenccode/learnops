"""Read what is in a media file through ffprobe."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import messages
from .errors import TranscodeError
from .limits import INPUT_LIMITS
from .runner import Runner


@dataclass(frozen=True)
class MediaInfo:
    width: int
    height: int
    video_codec: str
    audio_codec: str | None
    duration_s: float
    pix_fmt: str
    sample_aspect_ratio: str  # "" when ffprobe does not state it
    rotation: int  # degrees a player is told to turn the picture


def _rotation(video: dict[str, Any]) -> int:
    for data in video.get("side_data_list", []):
        if "rotation" in data:
            return int(data["rotation"])
    return int(video.get("tags", {}).get("rotate", 0))


def parse_probe(text: str) -> MediaInfo:
    try:
        data = json.loads(text)
        streams = data.get("streams", [])
        video = next(s for s in streams if s.get("codec_type") == "video")
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        duration = float(data.get("format", {}).get("duration", 0))
        info = MediaInfo(
            int(video["width"]),
            int(video["height"]),
            str(video["codec_name"]),
            str(audio["codec_name"]) if audio else None,
            duration,
            str(video.get("pix_fmt", "")),
            str(video.get("sample_aspect_ratio", "")),
            _rotation(video),
        )
    except StopIteration:
        raise TranscodeError(messages.ERR_NO_VIDEO) from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise TranscodeError(messages.ERR_PROBE) from None
    if info.duration_s <= 0:
        raise TranscodeError(messages.ERR_NO_DURATION)
    return info


def probe(runner: Runner, ffprobe: str, path: Path) -> MediaInfo:
    command = [
        ffprobe, "-v", "error", *INPUT_LIMITS, "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]  # fmt: skip
    result = runner.run(command)
    if result.returncode != 0:
        raise TranscodeError(messages.ERR_PROBE)
    return parse_probe(result.stdout)

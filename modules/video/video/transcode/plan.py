"""Decide what to make. "When needed" (FR-V-03): a source that already is 1280x720 H.264 with AAC
(or no audio) is copied as `720p.mp4`, not encoded a second time."""

from dataclasses import dataclass
from typing import Literal

from .probe import MediaInfo

MAIN_WIDTH, MAIN_HEIGHT = 1280, 720
LOW_WIDTH, LOW_HEIGHT = 640, 360


@dataclass(frozen=True)
class Plan:
    main: Literal["copy", "transcode"]
    lowres: bool


def make_plan(info: MediaInfo, lowres: bool) -> Plan:
    compliant = (
        (info.width, info.height) == (MAIN_WIDTH, MAIN_HEIGHT)
        and info.video_codec == "h264"
        and info.audio_codec in (None, "aac")
    )
    return Plan("copy" if compliant else "transcode", lowres)

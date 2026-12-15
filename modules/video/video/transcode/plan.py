"""Decide what to make. "When needed" (FR-V-03): a source whose picture and sound a browser can
already play (1280x720 H.264 in yuv420p with square pixels and no rotation, AAC or no audio) is not
encoded a second time. Its streams are copied into a new MP4 with faststart, because the file around
them may be Matroska or MOV, or have its index at the end."""

from dataclasses import dataclass
from typing import Literal

from .probe import MediaInfo

MAIN_WIDTH, MAIN_HEIGHT = 1280, 720
LOW_WIDTH, LOW_HEIGHT = 640, 360
SQUARE_PIXELS = ("1:1", "0:1", "")  # "0:1" is unknown, which players show as square


@dataclass(frozen=True)
class Plan:
    main: Literal["remux", "transcode"]
    lowres: bool


def make_plan(info: MediaInfo, lowres: bool) -> Plan:
    compliant = (
        (info.width, info.height) == (MAIN_WIDTH, MAIN_HEIGHT)
        and info.video_codec == "h264"
        and info.audio_codec
        in (
            None,
            "aac",
        )  # None stays: this reads a probe only; run_transcode refuses it
        and info.pix_fmt == "yuv420p"
        and info.sample_aspect_ratio in SQUARE_PIXELS
        and info.rotation % 360 == 0
    )
    return Plan("remux" if compliant else "transcode", lowres)

"""Settings from environment variables (CLAUDE.md §2.3): names are in `.env.example`."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from . import messages
from .settings import FfmpegSettings

ENCODER_FORM = re.compile(r"[A-Za-z0-9_-]+")


class ConfigError(Exception):
    """A setting is missing or wrong; the text says which and what to do."""


def _flag(env: Mapping[str, str], name: str) -> bool:
    value = env.get(name, "false").strip().lower()
    if value not in ("true", "false"):
        raise ConfigError(messages.ERR_BAD_FLAG.format(name=name))
    return value == "true"


@dataclass(frozen=True)
class TranscodeSettings:
    ffmpeg: str
    ffprobe: str
    encoder: str
    lowres_360p: bool
    timeout_seconds: int

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "TranscodeSettings":
        encoder = env.get("FFMPEG_H264_ENCODER", "").strip()
        if not encoder:
            raise ConfigError(messages.ERR_NEED_ENCODER)
        if not ENCODER_FORM.fullmatch(encoder):
            raise ConfigError(messages.ERR_BAD_ENCODER)
        shared = FfmpegSettings.from_env(
            env
        )  # the same rules as every other ffmpeg step
        return cls(
            ffmpeg=shared.ffmpeg,
            ffprobe=shared.ffprobe,
            encoder=encoder,
            timeout_seconds=shared.timeout_seconds,
            lowres_360p=_flag(env, "FEATURE_LOWRES_360P"),
        )

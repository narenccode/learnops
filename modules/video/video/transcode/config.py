"""Settings from environment variables (CLAUDE.md §2.3): names are in `.env.example`."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from . import messages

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
        try:
            timeout = int(env.get("FFMPEG_TIMEOUT_SECONDS", "7200"))
        except ValueError:
            raise ConfigError(messages.ERR_BAD_TIMEOUT) from None
        if timeout <= 0:
            raise ConfigError(messages.ERR_BAD_TIMEOUT)
        return cls(
            ffmpeg=env.get("FFMPEG_PATH", "").strip() or "ffmpeg",
            ffprobe=env.get("FFPROBE_PATH", "").strip() or "ffprobe",
            encoder=encoder,
            lowres_360p=_flag(env, "FEATURE_LOWRES_360P"),
            timeout_seconds=timeout,
        )

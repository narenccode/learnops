"""ffmpeg settings from the environment (PRD OPS-02): deployment settings, not `--config` keys
(decision 0020).

Shared by every step that starts ffmpeg or ffprobe (captions now; transcode in draft #309, which
must use this file instead of its own copy). None of these is a secret.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from . import messages
from .errors import TranscodeError

DEFAULT_TIMEOUT_SECONDS = 7200  # the same as draft #309


@dataclass(frozen=True)
class FfmpegSettings:
    ffmpeg: str
    ffprobe: str
    timeout_seconds: int

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "FfmpegSettings":
        raw = env.get("FFMPEG_TIMEOUT_SECONDS", "").strip()
        timeout = DEFAULT_TIMEOUT_SECONDS
        if raw:
            try:
                timeout = int(raw)
            except ValueError:
                timeout = 0
            if timeout <= 0:
                raise TranscodeError(
                    messages.ERR_BAD_TIMEOUT_SETTING.format(
                        value=raw, default=DEFAULT_TIMEOUT_SECONDS
                    )
                )
        return cls(
            # Empty means the program found on PATH, as .env.example says.
            ffmpeg=env.get("FFMPEG_PATH", "").strip() or "ffmpeg",
            ffprobe=env.get("FFPROBE_PATH", "").strip() or "ffprobe",
            timeout_seconds=timeout,
        )

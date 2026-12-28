"""The smoke test's settings. All come from the environment, never the command line (the session is a secret)."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from video.smoke import messages

VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv", ".webm")
MAX_VIDEO_BYTES = 200 * 1024**2  # a smoke test uses a small clip
LOOPBACK = ("localhost", "127.0.0.1", "::1")
PREFIX_PATH = re.compile(
    r"^(/[A-Za-z0-9._~-]+)*$"
)  # a proxy path prefix such as /video
DEFAULT_TIMEOUT = 1800
DEFAULT_POLL = 5


class SettingError(Exception):
    """A setting is missing or wrong. The message names the variable, never its value."""


@dataclass(frozen=True)
class SmokeSettings:
    base_url: str
    session: str  # a secret: never printed, never in the result
    video: Path
    timeout_seconds: int
    poll_seconds: int
    captions: bool  # True once the speech service and model exist: then captions and chapters are required

    @property
    def origin(self) -> str:
        """Scheme and host only: the `Origin` header carries no path."""
        parts = urlsplit(self.base_url)
        return f"{parts.scheme}://{parts.netloc}"

    @property
    def prefix(self) -> str:
        """The path the proxy serves Video under (`/video`), or an empty string."""
        return urlsplit(self.base_url).path

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "SmokeSettings":
        base = _required(env, "VIDEO_SMOKE_BASE_URL").rstrip("/")
        parts = urlsplit(base)
        try:
            # The session cookie goes on every request: plain http only for this computer (development).
            secure = parts.scheme == "https" or (
                parts.scheme == "http" and parts.hostname in LOOPBACK
            )
            ok = secure and bool(parts.hostname) and parts.port != 0
        except ValueError:
            ok = False
        if (
            not ok
            or any(c.isspace() for c in base)
            or parts.query
            or parts.fragment
            or not PREFIX_PATH.match(parts.path)
        ):
            raise SettingError(messages.BAD_URL.format(name="VIDEO_SMOKE_BASE_URL"))
        session = _required(env, "VIDEO_SMOKE_SESSION")
        _required(
            env, "VIDEO_DATABASE_URL"
        )  # the cleanup needs it; without it nothing is created
        video = Path(_required(env, "VIDEO_SMOKE_VIDEO"))
        if (
            video.suffix.lower() not in VIDEO_SUFFIXES
            or not video.is_file()
            or not (0 < video.stat().st_size <= MAX_VIDEO_BYTES)
        ):
            raise SettingError(messages.NO_FILE.format(name="VIDEO_SMOKE_VIDEO"))
        return cls(
            base,
            session,
            video,
            _seconds(env, "VIDEO_SMOKE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT),
            _seconds(env, "VIDEO_SMOKE_POLL_SECONDS", DEFAULT_POLL),
            _flag(env, "VIDEO_SMOKE_CAPTIONS"),
        )


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise SettingError(messages.NO_SETTING.format(name=name))
    return value


def _seconds(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    if not (raw.isascii() and raw.isdigit() and 0 < int(raw) <= 86400):
        raise SettingError(messages.BAD_NUMBER.format(name=name, default=default))
    return int(raw)


def _flag(env: Mapping[str, str], name: str) -> bool:
    raw = env.get(name, "").strip().lower()
    if raw in ("", "false"):
        return False
    if raw == "true":
        return True
    raise SettingError(messages.BAD_FLAG.format(name=name))


def from_os() -> SmokeSettings:
    return SmokeSettings.from_env(os.environ)

"""The smoke test's settings. All come from the environment, never the command line (the session is a
secret)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from urllib.parse import urlsplit

from grading import messages

LOOPBACK: Final = ("localhost", "127.0.0.1", "::1")
PREFIX_PATH: Final = re.compile(
    r"(/[A-Za-z0-9._~-]+)*"
)  # a proxy path prefix such as /grading
DEFAULT_TIMEOUT: Final = 300
DEFAULT_POLL: Final = 5


class SettingError(Exception):
    """A setting is missing or wrong. The message names the variable, never its value."""


@dataclass(frozen=True)
class SmokeSettings:
    base_url: str
    session: str  # a secret: never printed, never in the result
    course: int  # the Moodle course id of the course the harness restored
    timeout_seconds: int
    poll_seconds: int
    drafts: bool  # True once the model is set up: then a draft is required

    @property
    def origin(self) -> str:
        """Scheme and host only: the `Origin` header carries no path."""
        parts = urlsplit(self.base_url)
        return f"{parts.scheme}://{parts.netloc}"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> SmokeSettings:
        base = _required(env, "GRADING_SMOKE_BASE_URL").rstrip("/")
        if not _safe_address(base):
            raise SettingError(
                messages.SMOKE_BAD_URL.format(name="GRADING_SMOKE_BASE_URL")
            )
        session = _required(env, "GRADING_SMOKE_SESSION")
        course = _required(env, "GRADING_SMOKE_COURSE")
        if not (course.isascii() and course.isdigit() and 0 < int(course) < 2**63):
            raise SettingError(
                messages.SMOKE_BAD_COURSE.format(name="GRADING_SMOKE_COURSE")
            )
        return cls(
            base,
            session,
            int(course),
            _seconds(env, "GRADING_SMOKE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT),
            _seconds(env, "GRADING_SMOKE_POLL_SECONDS", DEFAULT_POLL),
            _flag(env, "GRADING_SMOKE_DRAFTS"),
        )


def _safe_address(base: str) -> bool:
    """The session cookie goes on every request: https, or plain http only for this computer."""
    parts = urlsplit(base)
    try:
        secure = parts.scheme == "https" or (
            parts.scheme == "http" and parts.hostname in LOOPBACK
        )
        port_ok = parts.port != 0
    except ValueError:
        return False
    return (
        secure
        and port_ok
        and bool(parts.hostname)
        and "@" not in parts.netloc
        and not any(c.isspace() for c in base)
        and not parts.query
        and not parts.fragment
        and PREFIX_PATH.fullmatch(parts.path) is not None
    )


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise SettingError(messages.SMOKE_NO_SETTING.format(name=name))
    return value


def _seconds(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    if not (raw.isascii() and raw.isdigit() and 0 < int(raw) <= 86400):
        raise SettingError(messages.SMOKE_BAD_NUMBER.format(name=name, default=default))
    return int(raw)


def _flag(env: Mapping[str, str], name: str) -> bool:
    raw = env.get(name, "").strip().lower()
    if raw in ("", "false"):
        return False
    if raw == "true":
        return True
    raise SettingError(messages.SMOKE_BAD_FLAG.format(name=name))

"""The web service's settings, from environment variables only (PRD OPS-02, C-06).

None is a secret except the database address, which can hold a password: it is never shown by
`repr`, a log line or an error message. Each variable is in `.env.example`.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from .. import messages
from ..jobs.queue import QueueSettings, SettingsError, load_queue_settings

LOG_LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR")
DEFAULT_PORT: Final = 8030  # Studio 8000, Video 8010; 8020 left for the Checker
DEFAULT_TIMEOUT_SECONDS: Final = 5.0


class ConfigError(ValueError):
    """A setting is wrong. The message names it and says what to set; it never repeats a value
    that can hold a password."""


@dataclass(frozen=True)
class WebSettings:
    port: int = DEFAULT_PORT
    log_level: str = "INFO"
    lti_gateway_url: str | None = None
    lti_gateway_timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    database_url: str | None = field(default=None, repr=False)
    database_timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    # The address users open (shared with the gateway and Video): the `Origin` a change must come
    # from (SEC-09). Without it every route that changes something answers 503.
    gateway_base_url: str | None = None
    # The queue's settings (GRADING_JOB_*), for the jobs the service queues.
    queue: QueueSettings = field(default_factory=QueueSettings)
    # The built review pages (modules/grading/frontend/dist), served at /app/. None: not served.
    static_dir: str | None = None
    # What a reverse proxy removes before the request arrives (the lab's nginx serves Grading at
    # /grading/ and strips it), put back into the redirect from /app to /app/. Empty: none.
    public_prefix: str = ""

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> WebSettings:
        level = env.get("GRADING_LOG_LEVEL", "").strip().upper() or "INFO"
        if level not in LOG_LEVELS:
            raise ConfigError(
                messages.CONFIG_BAD_LOG_LEVEL.format(name="GRADING_LOG_LEVEL")
            )
        return cls(
            port=_port(env, "GRADING_WEB_PORT"),
            log_level=level,
            lti_gateway_url=_http_url(env, "GRADING_LTI_GATEWAY_URL"),
            lti_gateway_timeout_seconds=_seconds(
                env, "GRADING_LTI_GATEWAY_TIMEOUT_SECONDS"
            ),
            database_url=_database_url(env, "GRADING_DATABASE_URL"),
            database_timeout_seconds=_seconds(env, "GRADING_DATABASE_TIMEOUT_SECONDS"),
            gateway_base_url=_http_url(env, "GATEWAY_BASE_URL"),
            queue=_queue(env),
            static_dir=_pages(env, "GRADING_STATIC_DIR"),
            public_prefix=_prefix(env, "GRADING_PUBLIC_PREFIX"),
        )


_PREFIX: Final = re.compile(r"/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*")


def _prefix(env: Mapping[str, str], name: str) -> str:
    """A path that starts with `/` and does not end with one, or "" when the setting is empty."""
    raw = env.get(name, "").strip()
    if not raw:
        return ""
    # A browser removes `.` and `..` path segments, so a prefix holding one would send the redirect
    # somewhere else than the configured prefix. Names that merely contain dots (`/a.b`) are fine.
    if not _PREFIX.fullmatch(raw) or {".", ".."} & set(raw.split("/")):
        raise ConfigError(messages.CONFIG_BAD_PREFIX.format(name=name))
    return raw


def _pages(env: Mapping[str, str], name: str) -> str | None:
    """The folder of the built pages, or None when the setting is empty. A folder without
    `index.html` stops the service at start, so a wrong path is found then, not by a mentor."""
    raw = env.get(name, "").strip()
    if not raw:
        return None
    if not (Path(raw) / "index.html").is_file():
        raise ConfigError(messages.CONFIG_NO_PAGES.format(name=name))
    return raw


def _queue(env: Mapping[str, str]) -> QueueSettings:
    try:
        return load_queue_settings(env)
    except SettingsError as error:  # its message names the variable, never its value
        raise ConfigError(str(error)) from None


def _port(env: Mapping[str, str], name: str) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return DEFAULT_PORT
    if raw.isascii() and raw.isdigit() and 1 <= int(raw) <= 65535:
        return int(raw)
    raise ConfigError(messages.CONFIG_BAD_PORT.format(name=name, default=DEFAULT_PORT))


def _seconds(env: Mapping[str, str], name: str) -> float:
    raw = env.get(name, "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        value = 0.0
    if not math.isfinite(value) or value <= 0:  # nan and inf too
        raise ConfigError(
            messages.CONFIG_BAD_SECONDS.format(
                name=name, default=DEFAULT_TIMEOUT_SECONDS
            )
        )
    return value


def _http_url(env: Mapping[str, str], name: str) -> str | None:
    """http or https, a host, and nothing that could change where a request goes."""
    raw = env.get(name, "").strip()
    if not raw:
        return None
    parts = urlsplit(raw)
    try:
        valid = (
            parts.scheme in ("http", "https")
            and bool(parts.hostname)
            and parts.username is None
            and not parts.query
            and not parts.fragment
            and parts.port != 0
        )
    except ValueError:  # a port that is not a number
        valid = False
    if not valid:
        raise ConfigError(messages.CONFIG_BAD_URL.format(name=name))
    return raw.rstrip("/")


def _database_url(env: Mapping[str, str], name: str) -> str | None:
    raw = env.get(name, "").strip()
    if not raw:
        return None
    if not raw.startswith(("postgresql://", "postgres://")) or raw.endswith("//"):
        raise ConfigError(messages.CONFIG_BAD_DATABASE_URL.format(name=name))
    return raw

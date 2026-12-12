"""Configuration from environment variables only (PRD OPS-02, C-06).

Nothing here is a secret. Variables are documented in `.env.example`; a bad value is refused with a
message that names the variable and says what to set instead. Only `VIDEO_*` names are read, so a
shared `.env` that also holds another module's settings cannot make this service fail.
"""

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass

from video import messages
from video.logs import configure_logging

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
DEFAULT_WEB_PORT = 8010
DEFAULT_WORKER_HEALTH_PORT = 8001
DEFAULT_WORKER_POLL_SECONDS = 5.0
DEFAULT_STEP_TIMEOUT_SECONDS = 9000.0  # above the 2 h an ffmpeg step may take


class ConfigError(ValueError):
    """A setting is missing or wrong. The message says which one and what to do."""


def _port(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if not 1 <= value <= 65535:
        raise ConfigError(
            messages.CONFIG_BAD_PORT.format(name=name, value=raw, default=default)
        )
    return value


def _seconds(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = 0.0
    # nan and inf are refused too: a worker that never wakes up, or never waits, is a bug.
    if not math.isfinite(value) or value <= 0:
        raise ConfigError(
            messages.CONFIG_BAD_SECONDS.format(name=name, value=raw, default=default)
        )
    return value


@dataclass(frozen=True)
class Settings:
    log_level: str
    web_port: int
    worker_poll_seconds: float
    worker_health_port: int
    step_timeout_seconds: float = DEFAULT_STEP_TIMEOUT_SECONDS

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        level = env.get("VIDEO_LOG_LEVEL", "").strip().upper() or "INFO"
        if level not in LOG_LEVELS:
            raise ConfigError(
                messages.CONFIG_BAD_LOG_LEVEL.format(
                    name="VIDEO_LOG_LEVEL", value=env.get("VIDEO_LOG_LEVEL", "")
                )
            )
        return cls(
            log_level=level,
            web_port=_port(env, "VIDEO_WEB_PORT", DEFAULT_WEB_PORT),
            worker_poll_seconds=_seconds(
                env, "VIDEO_WORKER_POLL_SECONDS", DEFAULT_WORKER_POLL_SECONDS
            ),
            worker_health_port=_port(
                env, "VIDEO_WORKER_HEALTH_PORT", DEFAULT_WORKER_HEALTH_PORT
            ),
            step_timeout_seconds=_seconds(
                env, "VIDEO_STEP_TIMEOUT_SECONDS", DEFAULT_STEP_TIMEOUT_SECONDS
            ),
        )


def load_or_exit(env: Mapping[str, str]) -> Settings:
    """Settings for a starting service: a bad value ends it with one log line and exit code 2."""
    try:
        return Settings.from_env(env)
    except ConfigError as error:
        configure_logging("INFO")
        logging.getLogger("video.config").error(str(error), extra={"action": "start"})
        raise SystemExit(2) from None

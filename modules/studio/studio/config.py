"""Configuration from environment variables only (PRD OPS-02, C-06).

Nothing here is a secret. Variables are documented in `.env.example`; a bad value is refused with a
message that names the variable and says what to set instead.
"""

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from contracts import ConfigError as ContractsConfigError
from contracts import ValidationConfig

from studio import messages
from studio.logs import configure_logging
from studio.package_zip import Limits

if TYPE_CHECKING:  # not imported at run time: the adapter pulls in boto3, which a start without storage does not need
    from media_storage.config import StorageSettings

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
DEFAULT_WEB_PORT = 8000
DEFAULT_WORKER_HEALTH_PORT = 8001
DEFAULT_WORKER_POLL_SECONDS = 5.0
# How long a worker holds a build before another may take it. It must cover one whole build: the worker
# renews the lease between the steps of a build, not during one.
DEFAULT_WORKER_LEASE_SECONDS = 60.0
# The zone in which a section's `start_date` is a midnight (see studio.backup).
DEFAULT_BUILD_TIMEZONE = "UTC"
DEFAULT_GATEWAY_TIMEOUT_SECONDS = 5.0
STORAGE_PREFIX = "STUDIO_STORAGE"  # the prefix libs/media_storage builds STUDIO_STORAGE_ROOT and the rest from
DEFAULT_DATABASE_TIMEOUT_SECONDS = 5.0
# SEC-05: decided by the owner and the peer (design section 12 item 30), and still settings.
_MB = 1024 * 1024
DEFAULT_MAX_UPLOAD_MB = Limits().max_upload_bytes // _MB
DEFAULT_MAX_UNZIPPED_MB = Limits().max_unzipped_bytes // _MB
DEFAULT_PRACTICE_QUESTIONS = 3
DEFAULT_PRACTICE_RETENTION_DAYS = 30
DEFAULT_MAX_ZIP_ENTRIES = Limits().max_entries
_MAX_LIMIT = (
    100_000  # far above any sensible value; stops a typo from setting no limit at all
)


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


def _whole_number(env: Mapping[str, str], name: str, default: int) -> int:
    """A whole number from 1 to 100000: `nan`, `inf`, `1.5`, `1e3`, `1_000` and signs are refused."""
    raw = env.get(name, "").strip()
    if not raw:
        return default
    value = int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 9 else 0
    if not 1 <= value <= _MAX_LIMIT:
        raise ConfigError(
            messages.CONFIG_BAD_LIMIT.format(name=name, value=raw, default=default)
        )
    return value


def _timezone(env: Mapping[str, str], name: str, default: str) -> str:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        ZoneInfo(raw)
    except (
        KeyError,
        ValueError,
        OSError,
    ):  # an unknown name, a name that is no path, no database
        raise ConfigError(
            messages.CONFIG_BAD_TIMEZONE.format(name=name, value=raw, default=default)
        ) from None
    return raw


def _flag(env: Mapping[str, str], name: str) -> bool:
    """`true` or `false` (any case); empty or missing is false. Anything else stops the service."""
    raw = env.get(name, "").strip()
    if not raw or raw.lower() == "false":
        return False
    if raw.lower() == "true":
        return True
    raise ConfigError(messages.CONFIG_BAD_FLAG.format(name=name, value=raw))


def _bounded(
    env: Mapping[str, str], name: str, default: int, low: int, high: int
) -> int:
    """A whole number from `low` to `high`; empty or missing is `default`. `1.5`, `1e1`, signs and
    digits of other scripts are refused, and the sentence names the variable and the range."""
    raw = env.get(name, "").strip()
    if not raw:
        return default
    value = int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 9 else low - 1
    if not low <= value <= high:
        raise ConfigError(
            messages.CONFIG_BAD_PRACTICE_NUMBER.format(
                name=name, value=raw, low=low, high=high, default=default
            )
        )
    return value


def split_idnumbers(raw: str) -> tuple[str, ...]:
    """The idnumbers of a comma-separated list: spaces and empty parts dropped, the order kept."""
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _protected_idnumbers(env: Mapping[str, str], name: str) -> tuple[str, ...]:
    identifiers = split_idnumbers(env.get(name, ""))
    try:
        ValidationConfig(protected_idnumbers=identifiers)
    except ContractsConfigError as error:
        raise ConfigError(
            messages.CONFIG_BAD_PROTECTED.format(name=name, reason=str(error))
        ) from None
    return identifiers


def _protected_section(env: Mapping[str, str], name: str) -> int | None:
    """The number of the section the template keeps for its protected items, or None when unset.

    There is no default: a guess could make a merge write over the template's own section (design
    section 12 item 13). 0 is the general section, so the number is 1 or more."""
    raw = env.get(name, "").strip()
    if not raw:
        return None
    value = int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 9 else 0
    if not 1 <= value <= _MAX_LIMIT:
        raise ConfigError(
            messages.CONFIG_BAD_PROTECTED_SECTION.format(name=name, value=raw)
        )
    return value


def _gateway_url(env: Mapping[str, str], name: str) -> str | None:
    raw = env.get(name, "").strip()
    if not raw:
        return None
    parts = urlsplit(raw)
    # http or https, a host, and nothing that could change where a request goes: no user name, query or
    # fragment. A path is allowed, for a gateway behind a prefix.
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
        raise ConfigError(messages.CONFIG_BAD_URL.format(name=name, value=raw))
    return raw.rstrip("/")


def _storage(env: Mapping[str, str]) -> "StorageSettings | None":
    """Where packages are kept, or None when no STUDIO_STORAGE_ variable is set.

    Studio has no default folder (a default would be Video's), and Release 2 ships only the local
    folder (design section 12 item 29)."""
    if not any(name.startswith(f"{STORAGE_PREFIX}_") for name in env):
        return None
    from media_storage.config import StorageConfigError, StorageSettings

    try:
        settings = StorageSettings.from_env(env, prefix=STORAGE_PREFIX)
    except StorageConfigError as error:
        raise ConfigError(str(error)) from None
    if settings.backend != "local":
        raise ConfigError(messages.CONFIG_STORAGE_ONLY_LOCAL)
    return settings


def _database_url(env: Mapping[str, str], name: str) -> str | None:
    raw = env.get(name, "").strip()
    if not raw:
        return None
    prefix = next(
        (p for p in ("postgresql://", "postgres://") if raw.startswith(p)), None
    )
    if prefix is None or len(raw) == len(prefix):
        # The value is not repeated: it can hold the password.
        raise ConfigError(messages.CONFIG_BAD_DATABASE_URL.format(name=name))
    return raw


@dataclass(frozen=True)
class Settings:
    log_level: str
    web_port: int
    worker_poll_seconds: float
    worker_health_port: int
    lti_gateway_url: str | None = None
    lti_gateway_timeout_seconds: float = DEFAULT_GATEWAY_TIMEOUT_SECONDS
    storage: "StorageSettings | None" = None
    # Can hold a password: never shown by repr, str or a log line.
    database_url: str | None = field(default=None, repr=False)
    database_timeout_seconds: float = DEFAULT_DATABASE_TIMEOUT_SECONDS
    # The address users open (the gateway's GATEWAY_BASE_URL): a save is accepted only from a page there.
    public_url: str | None = None
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_MB * _MB
    max_unzipped_bytes: int = DEFAULT_MAX_UNZIPPED_MB * _MB
    max_zip_entries: int = DEFAULT_MAX_ZIP_ENTRIES
    worker_lease_seconds: float = DEFAULT_WORKER_LEASE_SECONDS
    build_timezone: str = DEFAULT_BUILD_TIMEZONE
    # The idnumbers a site adds to final-project and course-feedback (PRD B1.4).
    protected_idnumbers: tuple[str, ...] = ()
    # The section number the template keeps for its protected items (PRD B1.4); no default.
    protected_section: int | None = None
    # FR-S-12 (Release 5, design 15.5): off unless a site turns practice on. While it is off an `h5p`
    # entry in a package is refused by name, as in Release 2.
    practice_enabled: bool = False
    # Questions, exercises or scenes a draft asks the model for (design 15.5, question A5), and how many
    # days a draft that was not approved is kept before it is deleted (design 15.7).
    practice_questions: int = DEFAULT_PRACTICE_QUESTIONS
    practice_retention_days: int = DEFAULT_PRACTICE_RETENTION_DAYS

    def validation_config(self) -> ValidationConfig:
        """The B1 checks as this site sets them."""
        return ValidationConfig(protected_idnumbers=self.protected_idnumbers)

    def limits(self) -> Limits:
        """The limits of a zip as settings: the other limits of the zip are fixed in `Limits`."""
        return Limits(
            max_upload_bytes=self.max_upload_bytes,
            max_unzipped_bytes=self.max_unzipped_bytes,
            max_entries=self.max_zip_entries,
        )

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        level = env.get("STUDIO_LOG_LEVEL", "").strip().upper() or "INFO"
        if level not in LOG_LEVELS:
            raise ConfigError(
                messages.CONFIG_BAD_LOG_LEVEL.format(
                    name="STUDIO_LOG_LEVEL", value=env.get("STUDIO_LOG_LEVEL", "")
                )
            )
        return cls(
            log_level=level,
            web_port=_port(env, "STUDIO_WEB_PORT", DEFAULT_WEB_PORT),
            worker_poll_seconds=_seconds(
                env, "STUDIO_WORKER_POLL_SECONDS", DEFAULT_WORKER_POLL_SECONDS
            ),
            worker_health_port=_port(
                env, "STUDIO_WORKER_HEALTH_PORT", DEFAULT_WORKER_HEALTH_PORT
            ),
            lti_gateway_url=_gateway_url(env, "STUDIO_LTI_GATEWAY_URL"),
            lti_gateway_timeout_seconds=_seconds(
                env,
                "STUDIO_LTI_GATEWAY_TIMEOUT_SECONDS",
                DEFAULT_GATEWAY_TIMEOUT_SECONDS,
            ),
            storage=_storage(env),
            database_url=_database_url(env, "STUDIO_DATABASE_URL"),
            database_timeout_seconds=_seconds(
                env,
                "STUDIO_DATABASE_TIMEOUT_SECONDS",
                DEFAULT_DATABASE_TIMEOUT_SECONDS,
            ),
            public_url=_gateway_url(env, "GATEWAY_BASE_URL"),
            max_upload_bytes=_whole_number(
                env, "STUDIO_MAX_UPLOAD_MB", DEFAULT_MAX_UPLOAD_MB
            )
            * _MB,
            max_unzipped_bytes=_whole_number(
                env, "STUDIO_MAX_UNZIPPED_MB", DEFAULT_MAX_UNZIPPED_MB
            )
            * _MB,
            max_zip_entries=_whole_number(
                env, "STUDIO_MAX_ZIP_ENTRIES", DEFAULT_MAX_ZIP_ENTRIES
            ),
            worker_lease_seconds=_seconds(
                env, "STUDIO_WORKER_LEASE_SECONDS", DEFAULT_WORKER_LEASE_SECONDS
            ),
            build_timezone=_timezone(
                env, "STUDIO_BUILD_TIMEZONE", DEFAULT_BUILD_TIMEZONE
            ),
            protected_idnumbers=_protected_idnumbers(env, "STUDIO_PROTECTED_IDNUMBERS"),
            protected_section=_protected_section(env, "STUDIO_PROTECTED_SECTION"),
            practice_enabled=_flag(env, "STUDIO_PRACTICE_ENABLED"),
            practice_questions=_bounded(
                env, "STUDIO_PRACTICE_QUESTIONS", DEFAULT_PRACTICE_QUESTIONS, 1, 10
            ),
            practice_retention_days=_bounded(
                env,
                "STUDIO_PRACTICE_RETENTION_DAYS",
                DEFAULT_PRACTICE_RETENTION_DAYS,
                1,
                365,
            ),
        )


def load_or_exit(env: Mapping[str, str]) -> Settings:
    """Settings for a starting service: a bad value ends it with one log line and exit code 2."""
    try:
        return Settings.from_env(env)
    except ConfigError as error:
        configure_logging("INFO")
        logging.getLogger("studio.config").error(str(error), extra={"action": "start"})
        raise SystemExit(2) from None

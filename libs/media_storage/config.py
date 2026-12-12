"""Storage configuration from environment variables only (PRD FR-V-12, OPS-02, C-06).

`<PREFIX>_STORAGE` chooses the backend; nothing else in the code knows which one is in use (EXT-04).
Each module passes its own prefix, so two modules can use the adapter with their own settings and
their own root: Video uses `MEDIA` (`MEDIA_STORAGE`, `MEDIA_ROOT`, `MEDIA_S3_*`), another module
can use, for example, `STUDIO_STORAGE`. Only `MEDIA` has a default root; any other prefix must
set its own root, so two modules on one host never share a folder by accident. The two S3 keys are secrets: they come from the environment,
are kept out of `repr` and `str`, and are never written to a log or an error message.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from media_storage import messages
from media_storage.base import MediaStore
from media_storage.local import LocalStore
from media_storage.s3 import S3Store, create_s3_client

DEFAULT_PREFIX = "MEDIA"
DEFAULT_ROOT = "/srv/learnops-media"
DEFAULT_REGION = "us-east-1"
PLACEHOLDER = "CHANGE_ME"
# Capital letters, digits and single underscores, starting with a letter and not ending in "_".
PREFIX_PATTERN = re.compile(r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)*")


class StorageConfigError(ValueError):
    """A storage setting is missing or wrong. The message names the variable and what to do."""


@dataclass(frozen=True)
class _Names:
    backend: str
    root: str
    s3_endpoint: str
    s3_bucket: str
    s3_region: str
    s3_access_key: str
    s3_secret_key: str


def _names(prefix: str) -> _Names:
    if not PREFIX_PATTERN.fullmatch(prefix):
        raise StorageConfigError(messages.CONFIG_BAD_PREFIX)
    return _Names(
        backend=f"{prefix}_STORAGE",
        root=f"{prefix}_ROOT",
        s3_endpoint=f"{prefix}_S3_ENDPOINT",
        s3_bucket=f"{prefix}_S3_BUCKET",
        s3_region=f"{prefix}_S3_REGION",
        s3_access_key=f"{prefix}_S3_ACCESS_KEY",
        s3_secret_key=f"{prefix}_S3_SECRET_KEY",
    )


def variable_names(prefix: str = DEFAULT_PREFIX) -> tuple[str, ...]:
    """Every variable the adapter reads for this prefix (for `.env.example` and its test)."""
    names = _names(prefix)
    return (
        names.backend,
        names.root,
        names.s3_endpoint,
        names.s3_bucket,
        names.s3_region,
        names.s3_access_key,
        names.s3_secret_key,
    )


@dataclass(frozen=True)
class StorageSettings:
    backend: str
    root: str
    s3_endpoint: str
    s3_bucket: str
    region: str
    s3_access_key: str = field(repr=False)
    s3_secret_key: str = field(repr=False)

    @classmethod
    def from_env(
        cls, env: Mapping[str, str], prefix: str = DEFAULT_PREFIX
    ) -> "StorageSettings":
        names = _names(prefix)
        backend = env.get(names.backend, "").strip().lower() or "local"
        if backend not in ("local", "s3"):
            raise StorageConfigError(
                messages.CONFIG_BAD_BACKEND.format(
                    name=names.backend, value=env.get(names.backend, "")
                )
            )
        settings = cls(
            backend=backend,
            root=env.get(names.root, "").strip() or DEFAULT_ROOT,
            s3_endpoint=env.get(names.s3_endpoint, "").strip(),
            s3_bucket=env.get(names.s3_bucket, "").strip(),
            region=env.get(names.s3_region, "").strip() or DEFAULT_REGION,
            s3_access_key=env.get(names.s3_access_key, "").strip(),
            s3_secret_key=env.get(names.s3_secret_key, "").strip(),
        )
        settings._check(env, names, require_root=prefix != DEFAULT_PREFIX)
        return settings

    def _check(
        self, env: Mapping[str, str], names: _Names, *, require_root: bool
    ) -> None:
        if self.backend == "local":
            blank = not env.get(names.root, "").strip()
            if blank and (require_root or names.root in env):
                raise StorageConfigError(
                    messages.CONFIG_MISSING.format(name=names.root, backend="local")
                )
            return
        for name, value in (
            (names.s3_bucket, self.s3_bucket),
            (names.s3_access_key, self.s3_access_key),
            (names.s3_secret_key, self.s3_secret_key),
        ):
            if not value or value == PLACEHOLDER:
                raise StorageConfigError(
                    messages.CONFIG_MISSING.format(name=name, backend="s3")
                )
        if self.s3_endpoint:
            parts = urlsplit(self.s3_endpoint)
            # The address is never echoed: it may carry a user name and password.
            if (
                parts.scheme not in ("http", "https")
                or not parts.hostname
                or parts.username
            ):
                raise StorageConfigError(
                    messages.CONFIG_BAD_ENDPOINT.format(name=names.s3_endpoint)
                )


def create_store(settings: StorageSettings) -> MediaStore:
    """The backend chosen by `<PREFIX>_STORAGE`."""
    if settings.backend == "s3":
        return S3Store(create_s3_client(settings), settings.s3_bucket)
    return LocalStore(settings.root)

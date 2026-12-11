"""Storage configuration from environment variables only (PRD FR-V-12, OPS-02, C-06).

`MEDIA_STORAGE` chooses the backend; nothing else in the code knows which one is in use (EXT-04).
The two S3 keys are secrets: they come from the environment, are kept out of `repr` and `str`, and
are never written to a log or an error message.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from media_storage import messages
from media_storage.base import MediaStore
from media_storage.local import LocalStore
from media_storage.s3 import S3Store, create_s3_client

DEFAULT_ROOT = "/srv/learnops-media"
DEFAULT_REGION = "us-east-1"
PLACEHOLDER = "CHANGE_ME"


class StorageConfigError(ValueError):
    """A storage setting is missing or wrong. The message names the variable and what to do."""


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
    def from_env(cls, env: Mapping[str, str]) -> "StorageSettings":
        backend = env.get("MEDIA_STORAGE", "").strip().lower() or "local"
        if backend not in ("local", "s3"):
            raise StorageConfigError(
                messages.CONFIG_BAD_BACKEND.format(
                    name="MEDIA_STORAGE", value=env.get("MEDIA_STORAGE", "")
                )
            )
        settings = cls(
            backend=backend,
            root=env.get("MEDIA_ROOT", "").strip() or DEFAULT_ROOT,
            s3_endpoint=env.get("MEDIA_S3_ENDPOINT", "").strip(),
            s3_bucket=env.get("MEDIA_S3_BUCKET", "").strip(),
            region=env.get("MEDIA_S3_REGION", "").strip() or DEFAULT_REGION,
            s3_access_key=env.get("MEDIA_S3_ACCESS_KEY", "").strip(),
            s3_secret_key=env.get("MEDIA_S3_SECRET_KEY", "").strip(),
        )
        settings._check(env)
        return settings

    def _check(self, env: Mapping[str, str]) -> None:
        if self.backend == "local":
            if "MEDIA_ROOT" in env and not env["MEDIA_ROOT"].strip():
                raise StorageConfigError(
                    messages.CONFIG_MISSING.format(name="MEDIA_ROOT", backend="local")
                )
            return
        for name, value in (
            ("MEDIA_S3_BUCKET", self.s3_bucket),
            ("MEDIA_S3_ACCESS_KEY", self.s3_access_key),
            ("MEDIA_S3_SECRET_KEY", self.s3_secret_key),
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
                    messages.CONFIG_BAD_ENDPOINT.format(name="MEDIA_S3_ENDPOINT")
                )


def create_store(settings: StorageSettings) -> MediaStore:
    """The backend chosen by `MEDIA_STORAGE`."""
    if settings.backend == "s3":
        return S3Store(create_s3_client(settings), settings.s3_bucket)
    return LocalStore(settings.root)

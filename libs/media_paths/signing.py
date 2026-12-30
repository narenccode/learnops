import base64
import hashlib
import hmac
import os
import re
import time
from collections.abc import Callable, Mapping
from typing import Protocol, runtime_checkable
from urllib.parse import quote, urlsplit

from media_paths.validation import require_positive_int, validate_relative_path

DEFAULT_TTL_SECONDS = 3600

# PRD B6.4. "none" is the lab's; "hmac" and "s3" make addresses that expire (FR-X-11).
SUPPORTED_SIGNING_MODES = frozenset({"none", "hmac", "s3"})

MIN_SECRET_LENGTH = 32
MAX_S3_TTL_SECONDS = 7 * 24 * 3600  # the longest a SigV4 pre-signed address may last
_PARAM_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}")


class MediaSigningConfigError(ValueError):
    """Raised when the media-signing configuration is missing or invalid."""


@runtime_checkable
class MediaSigner(Protocol):
    """PRD B6.4: ``url = media_signing.sign(relative_path, ttl_seconds=3600)``."""

    def sign(self, relative_path: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str:
        """Return a URL for a relative media path, valid for ``ttl_seconds``."""
        ...


def _check_media_base_url(media_base_url: object) -> str:
    """Return the base URL without trailing slashes, or raise a clear error.

    Error messages never echo the URL itself, in case it carries credentials.
    """
    if not isinstance(media_base_url, str):
        raise TypeError(
            f"media_base_url must be a string, got {type(media_base_url).__name__}"
        )
    if any(char.isspace() or not char.isprintable() for char in media_base_url):
        raise ValueError(
            "media_base_url must not contain whitespace or control characters"
        )
    # Checked on the raw string: urlsplit reports "https://host/?" as an empty
    # query, which would still leave a "?" before the appended media path.
    if "?" in media_base_url or "#" in media_base_url:
        raise ValueError(
            "media_base_url must not contain a query string or fragment; "
            "set it to the plain base, e.g. https://media.example.com/media"
        )

    try:
        parsed = urlsplit(media_base_url)
    except ValueError:
        # urlsplit's own messages (e.g. "Invalid IPv6 URL") can quote part of
        # the URL, so a fixed message is raised instead.
        raise ValueError(
            "media_base_url is not a valid URL (check the brackets around an "
            "IPv6 address); use e.g. https://media.example.com/media"
        ) from None
    if parsed.scheme not in ("http", "https"):
        raise ValueError("media_base_url must start with http:// or https://")
    if not parsed.hostname:
        raise ValueError("media_base_url must include a host name")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(
            "media_base_url must not contain a user name or password; "
            "secrets belong in separate environment variables"
        )
    try:
        parsed.port
    except ValueError:
        raise ValueError("media_base_url has an invalid port") from None

    return media_base_url.rstrip("/")


class NoneSigner:
    """The ``none`` implementation of PRD B6.4, for the lab.

    It builds a plain URL from the media base URL. It adds no signature and no
    expiry, so it provides no access control: anyone with the URL can fetch the
    file for as long as the media store serves it.
    """

    def __init__(self, media_base_url: str) -> None:
        self.media_base_url = _check_media_base_url(media_base_url)

    def sign(self, relative_path: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str:
        """Return a plain media URL; ``ttl_seconds`` is validated but not applied."""
        _check_request(relative_path, ttl_seconds)
        encoded_path = quote(relative_path, safe="/")
        return f"{self.media_base_url}/{encoded_path}"


def _check_request(relative_path: str, ttl_seconds: int) -> None:
    if not validate_relative_path(relative_path):
        raise ValueError(
            "relative_path must be a safe relative media path, "
            "e.g. 'courses/python/01-basics/01-intro/720p.mp4' (PRD C-08)"
        )
    require_positive_int(ttl_seconds, "ttl_seconds")


class HmacSigner:
    """The ``hmac`` implementation: an expiry and an HMAC-SHA-256 signature in the query string.

    The media proxy must check each request with `verify`; without that check the address protects
    nothing.
    """

    def __init__(
        self,
        media_base_url: str,
        secret: str,
        *,
        expires_param: str = "expires",
        signature_param: str = "signature",
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.media_base_url = _check_media_base_url(media_base_url)
        if len(secret) < MIN_SECRET_LENGTH:
            raise ValueError(
                f"the signing secret needs at least {MIN_SECRET_LENGTH} characters"
            )
        names = (expires_param, signature_param)
        if not all(_PARAM_NAME.fullmatch(name) for name in names):
            raise ValueError("a parameter name must be letters, digits or '_'")
        if expires_param == signature_param:
            raise ValueError("the two parameter names must differ")
        self.expires_param, self.signature_param = names
        self._key = secret.encode("utf-8")
        self._clock = clock

    def sign(self, relative_path: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str:
        _check_request(relative_path, ttl_seconds)
        expires = int(self._clock()) + ttl_seconds
        query = (
            f"{self.expires_param}={expires}"
            f"&{self.signature_param}={self._signature(relative_path, expires)}"
        )
        return f"{self.media_base_url}/{quote(relative_path, safe='/')}?{query}"

    def verify(self, relative_path: str, expires: str, signature: str) -> bool:
        """Whether this signature was made here for this path and expiry, and is still in time.

        ``relative_path`` is the decoded path under the media base URL. Junk answers False.
        """
        if not validate_relative_path(relative_path):
            return False
        # Digits only and short: int() of a very long string raises.
        if not re.fullmatch(r"[0-9]{1,12}", expires) or not signature.isascii():
            return False
        wanted = self._signature(relative_path, int(expires))
        if not hmac.compare_digest(wanted, signature):
            return False
        return self._clock() < int(expires)

    def _signature(self, relative_path: str, expires: int) -> str:
        # A path cannot hold a newline, so the two parts cannot run into each other.
        message = f"{relative_path}\n{expires}".encode()
        digest = hmac.new(self._key, message, hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class S3Signer:
    """The ``s3`` implementation: the store's own pre-signed address."""

    def __init__(self, presign: Callable[[str, int], str]) -> None:
        self._presign = presign

    def sign(self, relative_path: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str:
        _check_request(relative_path, ttl_seconds)
        if ttl_seconds > MAX_S3_TTL_SECONDS:
            raise ValueError(f"ttl_seconds must be {MAX_S3_TTL_SECONDS} or less for s3")
        return self._presign(relative_path, ttl_seconds)


def _s3_signer(env: Mapping[str, str]) -> S3Signer:
    # Imported here so that the other two modes need nothing beyond the standard library.
    from media_storage.config import StorageConfigError, StorageSettings
    from media_storage.s3 import S3Store, create_s3_client

    try:
        settings = StorageSettings.from_env(env)
    except StorageConfigError as error:
        raise MediaSigningConfigError(str(error)) from None
    if settings.backend != "s3":
        raise MediaSigningConfigError(
            "MEDIA_SIGNING='s3' needs the S3 store. Set MEDIA_STORAGE=s3."
        )
    # boto3 would otherwise pre-sign with the old SigV2 for some regions.
    client = create_s3_client(settings, signature_version="s3v4")
    store = S3Store(client, settings.s3_bucket)
    return S3Signer(store.presign)


def create_media_signer(environ: Mapping[str, str] | None = None) -> MediaSigner:
    """Select the media signer from MEDIA_SIGNING and the settings that mode needs.

    ``environ`` defaults to ``os.environ``; tests pass a plain dict.
    """
    env = os.environ if environ is None else environ

    mode = env.get("MEDIA_SIGNING")
    if mode is None:
        raise MediaSigningConfigError(
            "MEDIA_SIGNING is not set. Set it to 'none' for the lab (see .env.example)."
        )
    if mode not in SUPPORTED_SIGNING_MODES:
        raise MediaSigningConfigError(
            f"MEDIA_SIGNING={mode!r} is not a known signing mode. "
            "Use 'none', 'hmac' or 's3'."
        )
    if mode == "s3":
        return _s3_signer(env)

    media_base_url = env.get("MEDIA_BASE_URL")
    if not media_base_url:
        raise MediaSigningConfigError(
            "MEDIA_BASE_URL is not set. Set it to the media store's base URL "
            "(see .env.example)."
        )
    try:
        plain = NoneSigner(media_base_url)
    except ValueError as error:
        raise MediaSigningConfigError(f"MEDIA_BASE_URL is invalid: {error}") from None
    if mode == "none":
        return plain

    secret = env.get("MEDIA_SIGNING_SECRET", "")
    if not secret or secret == "CHANGE_ME":
        raise MediaSigningConfigError(
            "MEDIA_SIGNING_SECRET is not set. Set it to a long random value "
            "(see .env.example)."
        )
    try:
        return HmacSigner(
            media_base_url,
            secret,
            expires_param=env.get("MEDIA_SIGNING_EXPIRES_PARAM") or "expires",
            signature_param=env.get("MEDIA_SIGNING_SIGNATURE_PARAM") or "signature",
        )
    except ValueError as error:
        raise MediaSigningConfigError(f"hmac signing: {error}") from None

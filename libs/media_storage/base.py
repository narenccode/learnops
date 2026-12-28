"""The storage adapter interface and the key rules (PRD FR-V-12, EXT-04, C-08).

A key is a relative path inside the media store, built with libs/media_paths. The same key means
the same file on every backend, so swapping a backend is configuration, not code. Workers use only
this interface, never a local disk path, so a worker can run on another host (design Q3).
"""

from pathlib import Path
from typing import Protocol

from media_paths import validate_relative_path

from media_storage import messages

# Folders the pipeline owns (design section 9). Nothing under them is ever served as media.
RESERVED_SEGMENTS = (".pending", ".trash")
# The local backend writes here before moving a file into place; no key may live in it.
LOCAL_TEMP_SEGMENT = ".tmp-uploads"
DEFAULT_READ_LIMIT = 1_000_000


class StorageError(Exception):
    """A storage call failed. The message says what to do next and holds no key, path or secret."""


class InvalidKeyError(StorageError, ValueError):
    """The key is not a relative path inside the media store."""


class NotFoundError(StorageError):
    """The key does not exist."""


def check_key(key: object) -> str:
    if (
        not isinstance(key, str)
        or not validate_relative_path(key)
        or key.split("/")[0] == LOCAL_TEMP_SEGMENT
    ):
        raise InvalidKeyError(messages.KEY_INVALID)
    return key


def check_prefix(prefix: object) -> str:
    """A prefix is a folder (no trailing slash) or empty for the whole store."""
    if prefix == "":
        return ""
    if not isinstance(prefix, str) or not validate_relative_path(prefix):
        raise InvalidKeyError(messages.PREFIX_INVALID)
    return prefix


def servable(key: str) -> bool:
    """False for an invalid key and for anything under `.pending/` or `.trash/` at any depth.

    The future media route must check this before it serves a file (design section 9).
    """
    try:
        check_key(key)
    except InvalidKeyError:
        return False
    return not any(part in RESERVED_SEGMENTS for part in key.split("/"))


class MediaStore(Protocol):
    def put_file(self, key: str, source: Path) -> None:
        """Copy a local file into the store, streaming it. Replaces an existing key."""

    def read_head(self, key: str, length: int) -> bytes:
        """The first `length` bytes of a file (fewer if it is shorter), however large the file is."""

    def get_file(self, key: str, destination: Path) -> None:
        """Copy a stored file to a local path, streaming it. Leaves nothing behind on failure."""

    def put_bytes(self, key: str, data: bytes) -> None:
        """Store small content (a manifest, a caption file). Replaces an existing key."""

    def read_bytes(self, key: str, max_bytes: int = DEFAULT_READ_LIMIT) -> bytes:
        """Read small content; refuses a file larger than `max_bytes` (use `get_file`)."""

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None:
        """Remove a key. Safe to repeat: a missing key is not an error."""

    def move(self, source_key: str, destination_key: str) -> None:
        """Move a key, replacing the destination. Local: one atomic step. S3: copy then delete."""

    def list_keys(self, prefix: str = "") -> list[str]:
        """Every key under a folder (whole path parts only), sorted. An empty prefix lists all."""

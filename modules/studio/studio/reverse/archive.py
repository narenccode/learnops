"""Reading the XML files of a Moodle backup (`.mbz`) safely (FR-S-08; PRD C1.7; design section 8).

A `.mbz` is a gzip-compressed tar. A backup can come from anyone, so it is read as data: only its
`.xml` files are kept, in memory, and nothing is written to disk. A second pass (`read_stored_files`,
FR-S-12 slice 6b) keeps the few stored files the first pass found a practice item to need, each no
larger than one `.h5p` may be. The limits count what comes out
of the compression, not the size of the file, so a few kilobytes that unpack to gigabytes are
stopped while they are read. An entry that could leave the folder, a link, a device and the same
entry twice refuse the whole backup (module rule: an unsafe archive is never read in part).
"""

from __future__ import annotations

import gzip
import re
import tarfile
import zlib
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

from .. import messages
from ..backup.course_model import MAX_H5P_BYTES

DEFAULT_MAX_UNPACKED_BYTES = 200 * 1024 * 1024
DEFAULT_MAX_ENTRIES = 5000
# No XML file of a course backup comes near this; a larger one is not a real backup.
MAX_XML_BYTES = 20 * 1024 * 1024
_MEGABYTE = 1024 * 1024
# A tar header and its padding take 1,536 bytes per entry on top of the content.
_TAR_OVERHEAD = 1536
_DRIVE = re.compile(r"[A-Za-z]:")


class ReverseRefused(Exception):
    """The backup cannot be read. `message` says why and what to do, and names the file."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Limits:
    """What a backup may unpack to. The routes and the command line set them from the environment."""

    max_unpacked_bytes: int = DEFAULT_MAX_UNPACKED_BYTES
    max_entries: int = DEFAULT_MAX_ENTRIES


class _Readable(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...


class _Counting:
    """Hands on what is read and refuses as soon as more than `limit` bytes have come out."""

    def __init__(
        self, source: _Readable, limit: int, name: str, megabytes: int
    ) -> None:
        self._source = source
        self._left = limit
        self._refusal = messages.REVERSE_TOO_LARGE.format(name=name, limit=megabytes)

    def read(self, size: int = -1) -> bytes:
        data = self._source.read(size)
        self._left -= len(data)
        if self._left < 0:
            raise ReverseRefused(self._refusal)
        return data


def read_backup(path: Path, limits: Limits) -> dict[str, bytes]:
    """The `.xml` files of the backup at `path`, keyed by their path inside it.

    Raises `ReverseRefused` for a file that cannot be opened or read, an unsafe entry, or a limit."""
    return _open(path, limits, None)


def read_stored_files(
    path: Path, limits: Limits, wanted: Collection[str]
) -> dict[str, bytes]:
    """The stored files of the backup named in `wanted` (`files/<first two characters>/<hash>`).

    A second pass over the same archive, with the same limits and the same refusals for an unsafe
    entry. A file larger than one `.h5p` may be is left out, not read, and so is one that is not there:
    the caller says which item is missing its file."""
    if not wanted:
        return {}
    return _open(path, limits, frozenset(wanted))


def _open(
    path: Path, limits: Limits, wanted: frozenset[str] | None
) -> dict[str, bytes]:
    name = Path(path).name
    try:
        source = open(path, "rb")  # noqa: SIM115 - closed in the finally below
    except OSError:
        raise ReverseRefused(messages.REVERSE_NOT_OPENABLE.format(name=name)) from None
    try:
        return _read(source, name, limits, wanted)
    except (gzip.BadGzipFile, zlib.error, EOFError, tarfile.TarError, OSError):
        raise ReverseRefused(messages.REVERSE_NOT_A_BACKUP.format(name=name)) from None
    finally:
        source.close()


def _read(
    source: BinaryIO, name: str, limits: Limits, wanted: frozenset[str] | None
) -> dict[str, bytes]:
    allowed = limits.max_unpacked_bytes + limits.max_entries * _TAR_OVERHEAD
    counted = _Counting(
        gzip.GzipFile(fileobj=source),
        allowed,
        name,
        limits.max_unpacked_bytes // _MEGABYTE,
    )
    files: dict[str, bytes] = {}
    seen: set[str] = set()
    with tarfile.open(fileobj=counted, mode="r|") as tar:  # type: ignore[call-overload]
        for count, member in enumerate(tar, start=1):
            if count > limits.max_entries:
                raise ReverseRefused(
                    messages.REVERSE_TOO_MANY_ENTRIES.format(
                        name=name, limit=limits.max_entries
                    )
                )
            _check_member(member, name)
            if member.name in seen:
                raise ReverseRefused(
                    messages.REVERSE_DUPLICATE_ENTRY.format(
                        name=name, entry=member.name
                    )
                )
            seen.add(member.name)
            if wanted is not None:
                # The second pass: only the stored files asked for, and none above the size of an `.h5p`.
                if (
                    not member.isreg()
                    or member.name not in wanted
                    or member.size > MAX_H5P_BYTES
                ):
                    continue
            elif not member.isreg() or not member.name.endswith(".xml"):
                continue  # pictures, downloads and the archive index are never read
            elif member.size > MAX_XML_BYTES:
                raise ReverseRefused(
                    messages.REVERSE_XML_TOO_LARGE.format(
                        name=name, entry=member.name, limit=MAX_XML_BYTES // _MEGABYTE
                    )
                )
            handle = tar.extractfile(member)
            assert handle is not None  # a regular file always has content to read
            files[member.name] = handle.read()
    return files


def _check_member(member: tarfile.TarInfo, name: str) -> None:
    """Refuse an entry that is not a plain file or folder, or whose name could leave the folder."""
    unsafe = messages.REVERSE_UNSAFE_MEMBER.format(name=name, entry=member.name)
    if not (member.isreg() or member.isdir()):
        raise ReverseRefused(unsafe)  # a link, a device or a pipe
    parts = member.name.rstrip("/").split("/")
    if (
        "\\" in member.name
        or "\x00" in member.name
        or _DRIVE.match(member.name)
        or any(part in ("", ".", "..") for part in parts)
    ):
        raise ReverseRefused(unsafe)

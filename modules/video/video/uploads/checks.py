"""Refuse an upload by its name and size before it starts, and by its content when its first bytes
arrive: an extension alone proves nothing (SEC-05)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from video.uploads import messages

EXTENSIONS: Final = ("mp4", "mov", "mkv", "webm")
MAX_BYTES: Final = 4 * 1024**3  # 4 GB (FR-V-01)
DEFAULT_CHUNK_MB: Final = 90
# A chunk must fit under a proxy that limits requests to 100 MB (FR-V-01, G-8).
LARGEST_CHUNK_MB: Final = 95
HEAD_BYTES: Final = 4096  # how much of the start of a file the content check reads

_MOV_ATOMS: Final = (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")
_EBML: Final = b"\x1a\x45\xdf\xa3"  # the start of every Matroska and WebM file


class UploadRefused(Exception):
    """The file is refused; the message says why and what to do."""


class SettingError(Exception):
    """A setting is not usable."""


@dataclass(frozen=True)
class UploadLimits:
    max_bytes: int = MAX_BYTES
    chunk_bytes: int = DEFAULT_CHUNK_MB * 1024**2

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> UploadLimits:
        return cls(
            _number(env, "VIDEO_MAX_UPLOAD_BYTES", MAX_BYTES, MAX_BYTES),
            _number(env, "UPLOAD_CHUNK_MB", DEFAULT_CHUNK_MB, LARGEST_CHUNK_MB)
            * 1024**2,
        )


def _number(env: Mapping[str, str], name: str, default: int, maximum: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    if not (raw.isascii() and raw.isdigit() and 0 < int(raw) <= maximum):
        raise SettingError(messages.BAD_SETTING.format(name=name, maximum=maximum))
    return int(raw)


def _readable(size: int) -> str:
    """A size a mentor can read, never rounded up past the limit."""
    for unit, bytes_in_unit in (("GB", 1024**3), ("MB", 1024**2)):
        if size >= bytes_in_unit:
            return f"{size * 10 // bytes_in_unit / 10:g} {unit}"
    return f"{size} bytes"


def check_declared(
    filename: str, size: int, limits: UploadLimits, role: str = "main"
) -> str:
    """Before an upload starts: the extension (lowercase) if the name and size are acceptable.

    A camera or screen video is not converted (FR-V-02: stored and listed, not processed), so it must
    already be an mp4: the lesson folder names it `camera.mp4` or `screen.mp4` (B6.2)."""
    name, _, extension = filename.rpartition(".")
    extension = extension.lower()
    if not name or extension not in EXTENSIONS:  # no dot also leaves no name
        raise UploadRefused(messages.BAD_TYPE)
    if role != "main" and extension != "mp4":
        raise UploadRefused(messages.TRACK_NOT_MP4)
    if size <= 0:
        raise UploadRefused(messages.EMPTY)
    if size > limits.max_bytes:
        raise UploadRefused(
            messages.TOO_LARGE.format(limit=_readable(limits.max_bytes))
        )
    return extension


def check_content(extension: str, head: bytes) -> None:
    """The first `HEAD_BYTES` must be the container the extension names. This is a first filter:
    the transcode step still reads the whole file with ffprobe."""
    if extension == "mp4":
        ok = head[4:8] == b"ftyp"
    elif extension == "mov":
        # Older QuickTime files have no ftyp box. The ftyp brand is deliberately not checked: MP4 and
        # MOV are the same kind of container, both types are accepted and ffmpeg reads either, so an
        # MP4 named .mov is harmless and refusing it would only stop a mentor's upload.
        ok = head[4:8] in _MOV_ATOMS
    elif extension == "mkv":
        ok = head.startswith(_EBML) and (b"matroska" in head or b"webm" in head)
    elif extension == "webm":
        ok = head.startswith(_EBML) and b"webm" in head
    else:
        raise UploadRefused(messages.BAD_TYPE)
    if not ok:
        raise UploadRefused(messages.NOT_A_VIDEO.format(extension=extension))

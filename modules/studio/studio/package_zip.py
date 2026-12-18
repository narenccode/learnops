"""A course package as a zip, in and out (PRD FR-S-02, B1.1; Studio design §2).

An uploaded zip is untrusted (PRD SEC-05). Every entry is checked before anything is written, the
files are unpacked into a folder next to the target, and the target appears only when all of them
were written. Entry names are checked for Windows as well as Linux, so a package accepted on one
can be unpacked on the other.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
import unicodedata
import zipfile
import zlib
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from contracts import ValidationConfig, ValidationReport, validate_package
from contracts.source import DirectorySource

from . import messages

COURSE_YAML = "course.yaml"
# Left out both ways: they belong to Git or to the computer that made the zip, not to the course.
IGNORED = frozenset({".git", "__MACOSX", ".DS_Store"})
_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
_ENCRYPTED = 0x1
# What zipfile raises for a zip that is broken or uses a feature it cannot read.
_UNREADABLE = (zipfile.BadZipFile, NotImplementedError, ValueError)
_DEVICE_NAME = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", re.IGNORECASE)
_BAD_CHARACTERS = frozenset('\\:<>"|?*')
_MAX_NAME_BYTES = 255
_FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # the oldest date a zip can hold
_FIXED_MODE = (stat.S_IFREG | 0o644) << 16
_MB = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    """SEC-05 limits. The numbers are decided by the owner and the peer (§12 item 30); they stay settings."""

    max_upload_bytes: int = 50 * _MB
    max_unzipped_bytes: int = 200 * _MB
    max_entries: int = 5000
    max_path_bytes: int = 1024  # one entry name, with its folders
    max_depth: int = 20  # folders and file in one name


class ZipRefused(Exception):
    """The zip or folder cannot be used. `code` is stable; the text is for the mentor."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def unpack_zip(archive: Path, target: Path, *, limits: Limits = Limits()) -> None:
    """Unpack `archive` into `target` (new or empty), with every check of the zip itself and no B1 check.

    For a save that must not wait for validation (design section 12 item 36: the worker validates).
    A refused zip raises `ZipRefused` and leaves nothing behind."""
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ZipRefused("target_not_empty", messages.ZIP_TARGET_NOT_EMPTY)
    with _opened(archive, limits) as handle:
        _unpack(handle, _entries(handle.infolist(), limits), target)


def import_zip(
    archive: Path,
    target: Path,
    *,
    limits: Limits = Limits(),
    config: ValidationConfig | None = None,
) -> ValidationReport:
    """Unpack `archive` into `target` (new or empty) and validate the package (B1).

    A package with B1 errors is still unpacked, so that it can be corrected; the report lists
    them. A refused zip raises `ZipRefused` and leaves nothing behind."""
    unpack_zip(archive, target, limits=limits)
    return validate_package(DirectorySource(target), config=config)


class PackageReader:
    """Single files of a zip that `open_package` has already checked. Nothing is written to disk."""

    def __init__(
        self, handle: zipfile.ZipFile, entries: dict[str, zipfile.ZipInfo]
    ) -> None:
        self._handle = handle
        self._entries = entries

    def has(self, name: str) -> bool:
        return name in self._entries

    def read(self, name: str, *, max_bytes: int | None = None) -> bytes:
        """The file `name` (its path inside the package). A file larger than `max_bytes` is refused
        before it is read; the declared size is trusted only as far as zipfile itself does, which
        reads no more than that size."""
        info = self._entries.get(name)
        if info is None:
            text = messages.ZIP_MEMBER_MISSING.format(entry=_shown(name))
            raise ZipRefused("member_missing", text)
        if max_bytes is not None and info.file_size > max_bytes:
            text = messages.ZIP_MEMBER_TOO_LARGE.format(
                entry=_shown(name), limit=_size(max_bytes)
            )
            raise ZipRefused("member_too_large", text)
        try:
            with self._handle.open(info) as source:
                return source.read()
        except (*_UNREADABLE, zlib.error, EOFError) as error:
            raise ZipRefused("damaged", messages.ZIP_DAMAGED) from error


@contextmanager
def open_package(
    archive: Path, *, limits: Limits = Limits()
) -> Iterator[PackageReader]:
    """Check the whole zip as `import_zip` does, then read single files from it (FR-S-05).

    A zip that `import_zip` would refuse is refused here, with the same codes, before any file is
    read. Nothing is unpacked, so a preview costs the files it shows, not the package."""
    with _opened(archive, limits) as handle:
        yield PackageReader(handle, _entries(handle.infolist(), limits))


@contextmanager
def _opened(archive: Path, limits: Limits) -> Iterator[zipfile.ZipFile]:
    if archive.stat().st_size > limits.max_upload_bytes:
        raise _upload_too_large(limits)
    try:
        handle = zipfile.ZipFile(archive)
    except _UNREADABLE as error:
        raise ZipRefused("not_a_zip", messages.ZIP_NOT_A_ZIP) from error
    with handle:
        yield handle


def export_zip(folder: Path, archive: Path, *, limits: Limits = Limits()) -> None:
    """Write the package folder as a zip. The same files give the same bytes (with the same
    zlib), and a zip that `import_zip` would refuse under `limits` is not written."""
    root = folder.resolve()
    if archive.resolve().is_relative_to(root):
        raise ZipRefused("archive_inside_folder", messages.ZIP_INSIDE_FOLDER)
    found = _folder_files(root)
    names = sorted(found)
    _check_shapes(names, limits)
    _check_names(names)
    if COURSE_YAML not in found:
        raise ZipRefused("no_course_yaml", messages.ZIP_FOLDER_NO_COURSE)
    _check_amounts(len(names), sum(p.stat().st_size for p in found.values()), limits)

    descriptor, temporary = tempfile.mkstemp(prefix=".export-", dir=archive.parent)
    os.close(descriptor)
    try:
        with zipfile.ZipFile(temporary, "w") as handle:
            for name in names:
                info = zipfile.ZipInfo(name, date_time=_FIXED_DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3  # Unix, whichever system writes the zip
                info.external_attr = _FIXED_MODE
                handle.writestr(info, found[name].read_bytes())
        if os.path.getsize(temporary) > limits.max_upload_bytes:
            raise _upload_too_large(limits)
        os.replace(temporary, archive)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _entries(
    infos: Iterable[zipfile.ZipInfo], limits: Limits
) -> dict[str, zipfile.ZipInfo]:
    """The files to unpack, by their path inside the package. Checks all of them first."""
    # `orig_filename` is the name as stored; `filename` is already altered on Windows.
    kept = [
        info for info in infos if not info.is_dir() and not _ignored(info.orig_filename)
    ]
    names = [info.orig_filename for info in kept]
    _check_shapes(names, limits)
    _check_amounts(len(kept), sum(info.file_size for info in kept), limits)
    for info in kept:
        _check_entry(info)
    _check_names(names)
    prefix = _wrapper(names)
    return {info.orig_filename.removeprefix(prefix): info for info in kept}


def _unpack(
    handle: zipfile.ZipFile, entries: dict[str, zipfile.ZipInfo], target: Path
) -> None:
    staging = Path(tempfile.mkdtemp(prefix=".import-", dir=target.parent))
    try:
        for name, info in entries.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                # zipfile reads no more than the declared size, which was counted above.
                with handle.open(info) as source, path.open("xb") as written:
                    shutil.copyfileobj(source, written)
            except (*_UNREADABLE, zlib.error, EOFError) as error:
                raise ZipRefused("damaged", messages.ZIP_DAMAGED) from error
        if target.exists():
            target.rmdir()
        staging.rename(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _folder_files(root: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for current, folders, names in os.walk(root):
        folders[:] = [name for name in folders if name not in IGNORED]
        for name in (*folders, *names):
            if name in IGNORED:
                continue
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            # A link could pack a file from outside the package, so none is followed.
            if path.is_symlink() or path.is_junction():
                raise _unsafe(relative)
            if name in names:
                if not path.is_file():
                    raise _unsafe(relative)
                found[relative] = path
    return found


def _ignored(name: str) -> bool:
    return not IGNORED.isdisjoint(name.split("/"))


def _check_amounts(count: int, size: int, limits: Limits) -> None:
    if count > limits.max_entries:
        text = messages.ZIP_TOO_MANY_FILES.format(limit=limits.max_entries)
        raise ZipRefused("too_many_entries", text)
    if size > limits.max_unzipped_bytes:
        text = messages.ZIP_TOO_LARGE.format(limit=_size(limits.max_unzipped_bytes))
        raise ZipRefused("unzipped_too_large", text)


def _check_entry(info: zipfile.ZipInfo) -> None:
    if info.flag_bits & _ENCRYPTED:
        raise ZipRefused("encrypted", messages.ZIP_ENCRYPTED)
    if info.compress_type not in _METHODS:
        raise ZipRefused("unsupported_compression", messages.ZIP_COMPRESSION)
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFREG):  # a link or a device file
        raise _unsafe(info.orig_filename)


def _check_shapes(names: Iterable[str], limits: Limits) -> None:
    """Refuse a name that is too long, too deep or not UTF-8 before anything walks its folders:
    the name check grows with the square of the depth, and a very deep name overflows the
    stack (or the operating system) when unpacked."""
    for name in names:
        # Characters first: that is cheap, and a name over the limit is never encoded.
        if len(name) > limits.max_path_bytes or name.count("/") >= limits.max_depth:
            raise _too_long(name, limits)
        try:
            size = len(name.encode("utf-8"))  # strict: a zip name is UTF-8
        except UnicodeEncodeError:
            raise _unsafe(name) from None
        if size > limits.max_path_bytes:
            raise _too_long(name, limits)


def _check_names(names: Iterable[str]) -> None:
    """Each name is a safe relative path, and no two of them can collide on any system."""
    files: set[str] = set()
    folders: set[str] = set()
    for name in names:
        if not all(_safe_segment(segment) for segment in name.split("/")):
            raise _unsafe(name)
        key = unicodedata.normalize("NFC", name).casefold()
        parts = key.split("/")
        parents = {"/".join(parts[:end]) for end in range(1, len(parts))}
        if key in files or key in folders or parents & files:
            text = messages.ZIP_DUPLICATE.format(entry=_shown(name))
            raise ZipRefused("duplicate_entry", text)
        files.add(key)
        folders |= parents


def _safe_segment(segment: str) -> bool:
    return not (
        segment in ("", ".", "..")
        or segment.endswith((".", " "))  # Windows drops these
        or _DEVICE_NAME.fullmatch(segment)
        or any(c in _BAD_CHARACTERS or unicodedata.category(c) == "Cc" for c in segment)
        or len(segment.encode("utf-8", "surrogateescape")) > _MAX_NAME_BYTES
    )


def _wrapper(names: list[str]) -> str:
    """The single folder around the package ("name/"), or "" when course.yaml is at the top."""
    if COURSE_YAML in names:
        return ""
    tops = {name.split("/", 1)[0] for name in names}
    if len(tops) == 1:
        prefix = f"{tops.pop()}/"
        if prefix + COURSE_YAML in names:
            return prefix
    raise ZipRefused("no_course_yaml", messages.ZIP_NO_COURSE)


def _unsafe(name: str) -> ZipRefused:
    return ZipRefused("unsafe_entry", messages.ZIP_UNSAFE.format(entry=_shown(name)))


def _too_long(name: str, limits: Limits) -> ZipRefused:
    text = messages.ZIP_PATH_TOO_LONG.format(
        entry=_shown(name), bytes=limits.max_path_bytes, depth=limits.max_depth
    )
    return ZipRefused("path_too_long", text)


def _upload_too_large(limits: Limits) -> ZipRefused:
    text = messages.ZIP_TOO_LARGE.format(limit=_size(limits.max_upload_bytes))
    return ZipRefused("upload_too_large", text)


def _shown(name: str) -> str:
    return ascii(name)[:120]  # quoted, with control characters visible


def _size(count: int) -> str:
    return f"{count // _MB} MB" if count >= _MB else f"{count} bytes"

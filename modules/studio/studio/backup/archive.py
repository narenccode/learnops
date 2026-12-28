"""The `.mbz` container: a gzip tar that starts with `.ARCHIVE_INDEX` (decision 0028).

The same files and the same time give the same bytes: member order, owners, modes and the
gzip header carry nothing that changes between runs.
"""

from __future__ import annotations

import gzip
import io
import tarfile

INDEX_NAME = ".ARCHIVE_INDEX"


def _entries(files: dict[str, bytes]) -> list[str]:
    """Every folder and file, a folder before what it holds (`a/` sorts before `a/b`)."""
    paths = set(files)
    for path in files:
        parts = path.split("/")[:-1]
        for depth in range(1, len(parts) + 1):
            paths.add("/".join(parts[:depth]) + "/")
    return sorted(paths)


def _index(entries: list[str], files: dict[str, bytes], now: int) -> bytes:
    lines = [f"Moodle archive file index. Count: {len(entries)}"]
    for path in entries:
        if path.endswith("/"):
            lines.append(f"{path}\td\t0\t?")
        else:
            lines.append(f"{path}\tf\t{len(files[path])}\t{now}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def write_mbz(files: dict[str, bytes], *, now: int) -> bytes:
    """The bytes of a `.mbz` holding `files` (path inside the backup -> content)."""
    entries = _entries(files)
    index = _index(entries, files, now)
    buffer = io.BytesIO()
    with (
        gzip.GzipFile(
            filename="", mode="wb", fileobj=buffer, mtime=0, compresslevel=9
        ) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.USTAR_FORMAT) as tar,
    ):
        _add(tar, INDEX_NAME, index, now)
        for path in entries:
            if path.endswith("/"):
                info = tarfile.TarInfo(path.rstrip("/"))
                info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, now
                tar.addfile(info)
            else:
                _add(tar, path, files[path], now)
    return buffer.getvalue()


def _add(tar: tarfile.TarFile, name: str, content: bytes, now: int) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = len(content), 0o644, now
    tar.addfile(info, io.BytesIO(content))

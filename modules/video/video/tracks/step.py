"""Check the camera and screen files and copy them into the lesson folder as `camera.mp4` and `screen.mp4`.

The PRD names the files (B6.2) and says they are stored and listed, "not processed beyond validation" in v1, so
there is no re-encode: a file must already be an mp4. Everything is checked before anything is written, and each
file is copied to a part file and renamed into place, so a failure leaves no half file. Re-running overwrites only
these two files. The source stays where it is: retention removes raw uploads later (FR-V-15)."""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from video.tracks import messages

ROLES: Final = ("camera", "screen")
MAX_BYTES: Final = 4 * 1024**3  # the upload limit (FR-V-01)
HEAD_BYTES: Final = 12


class StepError(Exception):
    """The step stopped; the message says why and what to do, and holds no path."""


def output_name(role: str) -> str:
    return f"{role}.mp4"


def problem(role: str, path: Path) -> str | None:
    """Why this file cannot be used, or None. A link is refused, so a source cannot point outside the media."""
    try:
        info = path.lstat()
    except OSError:
        return messages.NOT_FOUND.format(role=role)
    if not stat.S_ISREG(info.st_mode):
        return messages.NOT_A_FILE.format(role=role)
    if info.st_size <= 0:
        return messages.EMPTY.format(role=role)
    if info.st_size > MAX_BYTES:
        return messages.TOO_LARGE.format(role=role, limit=f"{MAX_BYTES // 1024**3} GB")
    try:
        with path.open("rb") as handle:
            head = handle.read(HEAD_BYTES)
    except OSError:
        return messages.NOT_FOUND.format(role=role)
    # Every mp4 starts with a size, then `ftyp`. A file named .mp4 that is not one is refused here, not later.
    return None if head[4:8] == b"ftyp" else messages.NOT_MP4.format(role=role)


def check(sources: Mapping[str, Path]) -> list[str]:
    return [found for role, path in sources.items() if (found := problem(role, path))]


def run(folder: Path, sources: Mapping[str, Path]) -> list[str]:
    """Returns the names written. Raises StepError before writing anything when a file is not usable."""
    problems = check(sources)
    if problems:
        raise StepError(problems[0])
    written: list[str] = []
    for role, source in sources.items():
        name = output_name(role)
        part = folder / f".{name}.part"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, part)
            os.replace(part, folder / name)
        except OSError:
            part.unlink(missing_ok=True)
            raise StepError(messages.SAVE_FAILED.format(role=role)) from None
        written.append(name)
    return written

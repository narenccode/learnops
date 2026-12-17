"""Writing a Moodle backup (`.mbz`) from a course package (FR-S-06; PRD C1.5).

`build_mbz` is a library call: it reads a package folder and returns the bytes of a `.mbz` in
the Moodle 5.3 backup format (decision 0017; the shapes are in decision 0028). Taking build
jobs, keeping build records, `sections-only` mode and the restore check come in later slices.
That a file restores is proved only by the harness (design row 16), never by this module.
"""

from __future__ import annotations

from pathlib import Path

from contracts import ValidationConfig

from .archive import write_mbz
from .course_model import BuildRefused, read_course
from .files import course_files

DEFAULT_TIMEZONE = "UTC"


def build_mbz(
    root: Path,
    *,
    now: int,
    timezone: str = DEFAULT_TIMEZONE,
    config: ValidationConfig | None = None,
) -> bytes:
    """The `.mbz` for the package folder `root`, in `full` mode.

    `now` is the Unix time written into the files, so the same package and the same `now` give
    the same bytes. `timezone` (an IANA name) says in which zone a section's `start_date` is a
    midnight; it is `UTC` unless the caller says otherwise. Raises `BuildRefused`, naming every
    problem, when the package cannot be built; nothing is written then.
    """
    course = read_course(root, timezone=timezone, config=config)
    return write_mbz(course_files(course, now), now=now)


__all__ = ["BuildRefused", "build_mbz", "DEFAULT_TIMEZONE"]

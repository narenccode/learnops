"""Writing a Moodle backup (`.mbz`) from a course package (FR-S-06; PRD C1.5).

`build_mbz` is a library call: it reads a package folder and returns the bytes of a `.mbz` in
the Moodle 5.3 backup format (decision 0017; the shapes are in decision 0028). Taking build
jobs and keeping build records are in `builds.py`. A `sections-only` package (FR-S-07) is built
without section 0, and the finished files are checked again for anything protected.
That a file restores, or merges into a template, is proved only by the harness (design rows 16
and 500), never by this module.
"""

from __future__ import annotations

from pathlib import Path

from contracts import ValidationConfig

from .archive import write_mbz
from .course_model import BuildRefused, read_course, unlocks_outside_package
from .files import course_files
from .protected import DEFAULT_PROTECTED, protected_findings

DEFAULT_TIMEZONE = "UTC"


def build_mbz(
    root: Path,
    *,
    now: int,
    timezone: str = DEFAULT_TIMEZONE,
    config: ValidationConfig | None = None,
    mode: str | None = None,
    protected_section: int | None = None,
    practice_enabled: bool = False,
) -> bytes:
    """The `.mbz` for the package folder `root`, in the mode its course.yaml names.

    `now` is the Unix time written into the files, so the same package and the same `now` give
    the same bytes. `timezone` (an IANA name) says in which zone a section's `start_date` is a
    midnight; it is `UTC` unless the caller says otherwise. `mode`, when given, is the mode the
    build was asked for and must match course.yaml. `protected_section` is the number of the
    section the template keeps for its protected items; a `sections-only` build needs it and
    refuses a package that uses that number. `practice_enabled` (STUDIO_PRACTICE_ENABLED) says whether
    an `h5p` entry is built; while it is false such an entry is refused by name. Raises `BuildRefused`, naming every problem, when
    the package cannot be built; nothing is written then.
    """
    course = read_course(
        root,
        timezone=timezone,
        config=config,
        mode=mode,
        protected_section=protected_section,
        practice_enabled=practice_enabled,
    )
    files = course_files(course, now)
    if course.protected_section is not None:  # only a sections-only course has one
        reasons = protected_findings(
            files,
            idnumbers=(
                *DEFAULT_PROTECTED,
                *(config.protected_idnumbers if config else ()),
            ),
            section=course.protected_section,
        )
        if reasons:
            raise BuildRefused(reasons)
    return write_mbz(files, now=now)


__all__ = ["BuildRefused", "build_mbz", "unlocks_outside_package", "DEFAULT_TIMEZONE"]

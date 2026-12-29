"""Reads a course's check config from disk (FR-G-02, design 4.3(c), Q33).

The file is `GRADING_CHECKS_DIR/<site>/<course_shortname>.yaml` (a shortname is unique only within one Moodle
site). `check_config.py` knows the format; this module only finds the file and hands its text over.

What it refuses, before the format is looked at:
- a site or shortname that is not a plain file name, so a name can never reach outside the folder;
- a link or a folder in place of the file, so the file is the one the operator put there;
- a file over `MAX_BYTES`, which is not read at all.

No file is not an error: it returns None, and `plan_checks` turns that into "course_checks_missing".
Nothing here reads a learner's repository.
"""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path
from typing import Final

from . import messages
from .check_config import (
    MAX_BYTES,
    CheckConfig,
    CheckConfigError,
    Problem,
    parse_check_config,
)

MAX_NAME_CHARS: Final = 100
# One plain name: it starts with a letter or digit, so it is never "." or a hidden file, and "." is allowed
# inside it only when it is not doubled.
_PLAIN_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def load_course_check_config(
    directory: Path, site_id: str, shortname: str
) -> CheckConfig | None:
    """The check config of one course, None when the course has no file, or `CheckConfigError`."""
    _check_name(messages.CHECK_CONFIG_SITE, site_id)
    _check_name(messages.CHECK_CONFIG_SHORTNAME, shortname)
    path = directory / site_id / f"{shortname}.yaml"
    try:
        info = path.lstat()  # lstat: a link is looked at, not followed
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        raise _problem(messages.CHECK_CONFIG_UNREADABLE) from None
    if not stat.S_ISREG(info.st_mode):
        raise _problem(messages.CHECK_CONFIG_NOT_A_FILE)
    if info.st_size > MAX_BYTES:
        raise _problem(
            messages.CHECK_CONFIG_FILE_TOO_LARGE.format(limit=MAX_BYTES // 1024)
        )
    return parse_check_config(_read(path))


def _check_name(what: str, name: str) -> None:
    plain = (
        len(name) <= MAX_NAME_CHARS
        and _PLAIN_NAME.fullmatch(name) is not None
        and ".." not in name
    )
    if not plain:
        raise CheckConfigError(
            [
                Problem(
                    what,
                    messages.CHECK_CONFIG_NAME_NOT_ALLOWED.format(limit=MAX_NAME_CHARS),
                )
            ]
        )


def _read(path: Path) -> str:
    flags = os.O_RDONLY | getattr(
        os, "O_NOFOLLOW", 0
    )  # also refuses a link made after the check
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError:
        raise _problem(messages.CHECK_CONFIG_UNREADABLE) from None
    if len(data) > MAX_BYTES:
        raise _problem(
            messages.CHECK_CONFIG_FILE_TOO_LARGE.format(limit=MAX_BYTES // 1024)
        )
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise _problem(messages.CHECK_CONFIG_NOT_UTF8) from None


def _problem(what: str) -> CheckConfigError:
    return CheckConfigError([Problem(messages.CHECK_CONFIG_FILE, what)])

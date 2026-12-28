"""The module smoke tests as harness stages (FR-C-08).

Each module owns its smoke command (`python -m video.smoke`, `python -m grading.smoke`). The harness
only starts it and reads the result both use: the last line of stdout is one JSON object with a
`status`, and the exit code agrees (0 `pass`, 1 `fail`, 2 `not run`). How a command is started is a
setting, because it must run where its service runs (Video's needs that database and media).

The command inherits this process's environment, so its own `*_SMOKE_*` settings reach it. Nothing it
writes to stderr is kept, and a result that holds a session is not saved.
"""

import json
import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import messages

STATUSES = {0: "pass", 1: "fail", 2: "not run"}


@dataclass(frozen=True)
class SmokeTest:
    name: str
    command_variable: str
    session_variable: str
    course_variable: str = ""  # set when the command needs the restored course's id


VIDEO = SmokeTest("video", "CHECKER_VIDEO_SMOKE_COMMAND", "VIDEO_SMOKE_SESSION")
GRADING = SmokeTest(
    "grading",
    "CHECKER_GRADING_SMOKE_COMMAND",
    "GRADING_SMOKE_SESSION",
    "GRADING_SMOKE_COURSE",
)


def run_stage(
    test: SmokeTest, folder: Path, *, course_id: int | None, timeout: int
) -> tuple[str, str]:
    """The stage's status and detail; `smoke-<name>.json` in the run folder keeps the result."""
    text = os.environ.get(test.command_variable, "").strip()
    if not text:
        return "not run", messages.SMOKE_NOT_SET.format(name=test.command_variable)
    env = dict(os.environ)
    course = ""
    if test.course_variable:
        # A course set by hand wins: a session works only for the course it was launched from.
        course = env.get(test.course_variable, "").strip() or str(course_id or "")
        if not course:
            return "not run", messages.SMOKE_NO_COURSE
        env[test.course_variable] = course
    try:
        done = subprocess.run(
            shlex.split(text),
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "fail", messages.SMOKE_TIMED_OUT.format(seconds=timeout)
    except (OSError, ValueError):  # not found, not executable, or unbalanced quotes
        return "fail", messages.SMOKE_NOT_STARTED.format(name=test.command_variable)
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    result = _result(lines[-1] if lines else "", done.returncode)
    if result is None:
        return "fail", messages.SMOKE_UNREADABLE.format(code=done.returncode)
    status, line = result
    detail = messages.SMOKE_ON_COURSE.format(course=course) if course else ""
    session = env.get(test.session_variable, "")
    if session and session in line:
        detail += messages.SMOKE_NOT_SAVED
    else:
        name = f"smoke-{test.name}.json"
        (folder / name).write_text(line + "\n", encoding="utf-8")
        detail += messages.SMOKE_SEE.format(file=name)
    return status, detail.strip()


def _result(line: str, code: int) -> tuple[str, str] | None:
    """The status and the line, only when the line is a JSON result that agrees with the exit code."""
    try:
        loaded = json.loads(line)
    except ValueError:
        return None
    if code not in STATUSES or not isinstance(loaded, dict):
        return None
    if loaded.get("status") != STATUSES[code]:
        return None
    return STATUSES[code], line

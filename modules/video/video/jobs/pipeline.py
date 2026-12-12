"""The steps of a `process` job and how each is started: as its own program, with an argument list.

Each step is the module's existing command, so its checks and its user-facing messages apply here
too. `slides` and `manifest` are run by name; until those commands are on `main`, `slides` (optional)
is recorded as failed and `manifest` (required) fails the job.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PIPELINE = ("transcode", "transcribe", "chapters", "summary", "slides", "manifest")
# A lesson can be ready without these (B6.2: their files are optional).
OPTIONAL = frozenset({"summary", "slides"})
# step -> (feature flag, value used when it is unset)
FLAGS = {
    "summary": ("FEATURE_SUMMARIES", "false"),
    "slides": ("FEATURE_SLIDE_INDEX", "true"),
}
MODULES = {
    "transcode": "video.transcode",
    "transcribe": "video.captions",
    "chapters": "video.chapters",
    "summary": "video.summary",
    "slides": "video.slides",
    "manifest": "video.manifest",
}
MAX_ERROR = 500


@dataclass(frozen=True)
class Lesson:
    id: str
    course_slug: str
    lesson_id: str
    title: str
    iss: str
    lti_context_id: str
    source_key: str | None  # the completed main upload, relative to the storage root


class StepFailed(Exception):
    """The step did not finish. The text is safe to show: it comes from the step's own message."""


def commands(name: str, lesson: Lesson, root: Path) -> list[str]:
    key = f"courses/{lesson.course_slug}/{lesson.lesson_id}"
    start = [sys.executable, "-m", MODULES[name]]
    if name == "transcode":
        if not lesson.source_key:
            raise StepFailed(
                "No finished upload was found for this lesson. Upload the video again."
            )
        return [*start, str(root / lesson.source_key), str(root / key)]
    if name == "manifest":
        # One argument, so a title that starts with "-" is never read as an option.
        return [*start, key, f"--title={lesson.title}"]
    return [*start, key]


class Steps:
    """Runs one step and returns `succeeded` or `skipped`; raises StepFailed."""

    def __init__(
        self,
        env: Mapping[str, str],
        root: Path,
        timeout_s: float,
        run: Callable[..., Any] = subprocess.run,
    ) -> None:
        self._env = env
        self._root = root
        self._timeout = timeout_s
        self._run = run

    def __call__(self, name: str, lesson: Lesson) -> str:
        flag = FLAGS.get(name)
        if flag and self._env.get(flag[0], flag[1]).strip().lower() != "true":
            return "skipped"
        command = commands(name, lesson, self._root)
        try:
            result = self._run(
                command,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise StepFailed(
                f"The {name} step took too long and was stopped."
            ) from None
        except OSError:
            raise StepFailed(f"The {name} step could not be started.") from None
        if result.returncode != 0:
            raise StepFailed(_reason(name, result.stderr))
        return "succeeded"


def _reason(name: str, stderr: str) -> str:
    """The step's last message line. A traceback can hold paths, so none of it is kept."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    if not lines or "Traceback" in stderr:
        return f"The {name} step stopped unexpectedly. Retry; if it repeats, report the step name."
    return lines[-1][:MAX_ERROR]

"""The steps of a `process` job and how each is started: as its own program, with an argument list.

Each step is the module's existing command, so its checks and its user-facing messages apply here
too. `slides` and `manifest` are run by name; until those commands are on `main`, `slides` (optional)
is recorded as failed and `manifest` (required) fails the job.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from media_paths import require_slug, validate_relative_path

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
# Log and warning lines are not the step's message, and can name files.
_NOISE = re.compile(r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL):[\w.]+:|\w+Warning:")
_ADDRESS = re.compile(
    r"\b[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE
)  # it can hold a password
_JOINERS = "\u200c\u200d"  # needed to write Indic scripts

# What a step may see of the worker's environment (least privilege): the basics every program needs,
# the media and ffmpeg settings, and then only the credentials that step uses.
_BASE_NAMES = frozenset(
    {
        "PATH",
        "PATHEXT",
        "PYTHONPATH",
        "HOME",
        "USERPROFILE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LANG",
        "LC_ALL",
        "SITE_TIMEZONE",
        "LEARNOPS_ENV",
        "VIDEO_LOG_LEVEL",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
    }  # fmt: skip
)
_BASE_PREFIXES = ("MEDIA_", "FFMPEG_", "FFPROBE_", "FEATURE_")
_EXTRA_PREFIXES = {
    "transcribe": ("SPEECH_",),
    "chapters": ("MODEL_",),
    "summary": ("MODEL_",),
}
# A proxy address can hold a password, so only the steps that use the network get it.
_PROXIES = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")
_AUDIT = ("VIDEO_DATABASE_URL",)  # the steps that write their own audit entry
_EXTRA_NAMES = {
    "transcode": _AUDIT,
    "slides": _AUDIT,
    "manifest": _AUDIT,
    "transcribe": _PROXIES,
    "chapters": _PROXIES,
    "summary": (*_PROXIES, *_AUDIT),
}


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


_BAD_PATH = (
    "This lesson's folder name cannot be used. Upload the video again as a new lesson."
)


def step_env(name: str, env: Mapping[str, str]) -> dict[str, str]:
    prefixes = _BASE_PREFIXES + _EXTRA_PREFIXES.get(name, ())
    names = _BASE_NAMES | set(_EXTRA_NAMES.get(name, ()))
    kept = {
        k: v for k, v in env.items() if k.upper() in names or k.startswith(prefixes)
    }
    return {**kept, "PYTHONWARNINGS": "ignore"}


def commands(name: str, lesson: Lesson, root: Path) -> list[str]:
    try:  # the database does not check the course slug, so check before building any path
        require_slug(lesson.course_slug, "course_slug")
    except (TypeError, ValueError):
        raise StepFailed(_BAD_PATH) from None
    if not validate_relative_path(lesson.lesson_id) or (
        lesson.source_key is not None and not validate_relative_path(lesson.source_key)
    ):
        raise StepFailed(_BAD_PATH)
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
                env=step_env(name, self._env),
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
            raise StepFailed(_reason(name, result.stderr, self._root))
        return "succeeded"


def _clean(line: str) -> str:
    """Any whitespace becomes one space; control and direction characters go (a NUL breaks the save)."""
    kept = (
        " " if c.isspace() else c
        for c in line
        if c.isspace() or c.isprintable() or c in _JOINERS
    )
    return " ".join("".join(kept).split())


def _reason(name: str, stderr: str, root: Path) -> str:
    """The step's last message line. A traceback, warning or log line can hold paths, so none is kept."""
    cleaned = (_clean(line) for line in stderr.splitlines())
    lines = [line for line in cleaned if line and not _NOISE.search(line)]
    if not lines or "Traceback" in stderr:
        return f"The {name} step stopped unexpectedly. Retry; if it repeats, report the step name."
    said = lines[-1].replace(str(root), "<media>")
    return _ADDRESS.sub("<address>", said)[:MAX_ERROR]

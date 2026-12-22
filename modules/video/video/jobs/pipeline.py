"""The steps of a `process` job and how each is started: as its own program, with an argument list.

Each step is the module's existing command, so its checks and its user-facing messages apply here
too. `slides` and `manifest` are run by name; until those commands are on `main`, `slides` (optional)
is recorded as failed and `manifest` (required) fails the job.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from media_paths import require_slug, validate_relative_path

# `validate` checks the optional camera and screen files and puts them in the lesson folder (FR-V-02). It comes first,
# so a bad file is reported before the long transcode.
PIPELINE = (
    "validate",
    "transcode",
    "transcribe",
    "chapters",
    "summary",
    "slides",
    "manifest",
)
# A lesson can be ready without these (B6.2: their files are optional).
OPTIONAL = frozenset({"validate", "summary", "slides"})
# step -> (feature flag, value used when it is unset)
FLAGS = {
    "summary": ("FEATURE_SUMMARIES", "false"),
    "slides": ("FEATURE_SLIDE_INDEX", "true"),
}
MODULES = {
    "validate": "video.tracks",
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
    "validate": _AUDIT,
    "transcode": _AUDIT,
    "slides": _AUDIT,
    "manifest": _AUDIT,
    "transcribe": (*_PROXIES, *_AUDIT),  # the call logger writes shared.model_calls
    # the call logger writes shared.model_calls; the budget is the one setting the step reads itself
    "chapters": (*_PROXIES, *_AUDIT, "VIDEO_CHAPTERS_INPUT_BUDGET"),
    "summary": (
        *_PROXIES,
        *_AUDIT,
        "VIDEO_SUMMARY_INPUT_BUDGET",
    ),  # + audit entry, call logger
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
    approved: bool = False  # a mentor approved the files now served
    reprocess: bool = False  # set for a `reprocess` job (FR-V-11)
    camera_key: str | None = (
        None  # the completed optional uploads, relative to the storage root (FR-V-02)
    )
    screen_key: str | None = None

    @property
    def writes_aside(self) -> bool:
        """A re-run never writes over the served files. An approved lesson's new version then waits
        for approval (C-09); a draft's replaces the old one only when every step has finished."""
        return self.reprocess


WAITING = ".pending"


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


def output_root(lesson: Lesson, root: Path) -> Path:
    """The steps build every output path from their media root, so a waiting version needs no other change."""
    return root / WAITING if lesson.writes_aside else root


def commands(name: str, lesson: Lesson, root: Path) -> list[str]:
    try:  # the database does not check the course slug, so check before building any path
        require_slug(lesson.course_slug, "course_slug")
    except (TypeError, ValueError):
        raise StepFailed(_BAD_PATH) from None
    if not validate_relative_path(lesson.lesson_id) or any(
        k is not None and not validate_relative_path(k)
        for k in (lesson.source_key, lesson.camera_key, lesson.screen_key)
    ):
        raise StepFailed(_BAD_PATH)
    key = f"courses/{lesson.course_slug}/{lesson.lesson_id}"
    start = [sys.executable, "-m", MODULES[name]]
    if name == "transcode":
        if not lesson.source_key:
            raise StepFailed(
                "No finished upload was found for this lesson. Upload the video again."
            )
        return [
            *start,
            str(root / lesson.source_key),
            str(output_root(lesson, root) / key),
        ]
    if name == "validate":
        extra: list[str] = []
        for option, given in (
            ("--camera", lesson.camera_key),
            ("--screen", lesson.screen_key),
        ):
            if given:
                extra += [option, str(root / given)]
        return [*start, str(output_root(lesson, root) / key), *extra]
    if name == "manifest":
        # One argument, so a title that starts with "-" is never read as an option.
        return [*start, key, f"--title={lesson.title}"]
    return [*start, key]


def clear_waiting(lesson: Lesson, root: Path) -> None:
    """A new re-run starts from an empty waiting folder."""
    if not lesson.writes_aside:
        return
    commands(
        "manifest", lesson, root
    )  # refuses a folder name that could leave the store
    folder = root / WAITING / "courses" / lesson.course_slug / lesson.lesson_id
    if folder.is_dir():
        shutil.rmtree(folder)


def publish_draft(lesson: Lesson, root: Path, job_id: str) -> None:
    """Swap a draft lesson's finished re-run in, keeping the old folder under .trash/. Safe to
    repeat: a recovered job whose swap already happened finds nothing waiting."""
    if not lesson.reprocess or lesson.approved:
        return
    commands(
        "manifest", lesson, root
    )  # refuses a folder name that could leave the store
    folder = Path("courses") / lesson.course_slug / lesson.lesson_id
    new, live = root / WAITING / folder, root / folder
    if not new.is_dir():
        return
    old = root / ".trash" / folder / f"reprocess-{job_id}"
    if live.exists():
        old.parent.mkdir(parents=True, exist_ok=True)
        live.rename(old)
    try:
        live.parent.mkdir(parents=True, exist_ok=True)
        new.rename(live)
    except OSError:
        if old.exists():
            old.rename(live)
        raise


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

    def prepare(self, lesson: Lesson) -> None:
        clear_waiting(lesson, self._root)

    def publish(self, lesson: Lesson, job_id: str) -> None:
        publish_draft(lesson, self._root, job_id)

    def __call__(self, name: str, lesson: Lesson) -> str:
        if name == "validate" and not (lesson.camera_key or lesson.screen_key):
            return "skipped"  # no camera or screen file was uploaded: nothing to check
        flag = FLAGS.get(name)
        if flag and self._env.get(flag[0], flag[1]).strip().lower() != "true":
            return "skipped"
        command = commands(name, lesson, self._root)
        env = step_env(name, self._env)
        if lesson.writes_aside:
            env["MEDIA_ROOT"] = str(output_root(lesson, self._root))
        try:
            result = self._run(
                command,
                env=env,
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

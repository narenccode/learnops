"""Check every file of a lesson, then write cues.json and, last, lesson.json (FR-V-08, B6.2, B6.3).

Nothing is written unless every required file exists and every file present is valid, so a lesson
without lesson.json is not published and a lesson with it is complete. Release 3 has no cues
(FR-V-14 is Release 5), so a missing cues.json is written as an empty list.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from contracts import (
    check_within_duration,
    validate_chapters,
    validate_cues,
    validate_slides,
)
from contracts.lesson_files import CONTRACTS_DIR
from jsonschema import Draft202012Validator, FormatChecker
from media_paths.validation import require_slug
from model_interface.transcript import segment_time_errors
from model_interface.validation import b5_validator, first_problem

from video.manifest import messages
from media_storage.base import MediaStore, StorageError
from video.transcode.probe import MediaInfo, probe
from video.transcode.runner import Runner

PIPELINE_VERSION: Final = "1.0.0"  # PROPOSED until re-processing exists (FR-V-11)
MANIFEST: Final = "lesson.json"
CUES: Final = "cues.json"
REQUIRED: Final = (
    "720p.mp4", "poster.jpg", "captions.en.vtt", "transcript.en.json", "chapters.json",
)  # fmt: skip
OPTIONAL_TRACKS: Final = (
    ("main-low", "360p.mp4", 360),
    ("camera", "camera.mp4", None),
    ("screen", "screen.mp4", None),
)
MAX_BYTES: Final = 64 * 1024 * 1024


class StepError(Exception):
    """The step stopped; the message says why and what to do, and holds no file content."""


@dataclass(frozen=True)
class Plan:
    document: dict[str, Any]
    write_cues: bool


def names(lesson: str) -> tuple[str, str]:
    """course_slug and lesson_id from courses/<course>/<part>/<part> (the B6.1 templates)."""
    parts = lesson.split("/")
    try:
        if len(parts) != 4 or parts[0] != "courses":
            raise ValueError(lesson)
        course = require_slug(parts[1], "course_slug")
    except ValueError:
        raise StepError(messages.NOT_A_LESSON_PATH) from None
    return course, "/".join(parts[2:])


def _read(store: MediaStore, lesson: str, name: str) -> bytes:
    return store.read_bytes(f"{lesson}/{name}", MAX_BYTES)


def _json(store: MediaStore, lesson: str, name: str) -> Any:
    def refuse(constant: str) -> None:
        raise ValueError(constant)  # NaN and Infinity are not JSON

    try:
        return json.loads(_read(store, lesson, name), parse_constant=refuse)
    except (ValueError, RecursionError):
        raise StepError(messages.INVALID.format(name=name)) from None


def _main_track(
    store: MediaStore, lesson: str, runner: Runner, ffprobe: str
) -> MediaInfo:
    with tempfile.TemporaryDirectory(prefix="manifest-") as scratch:
        video = Path(scratch) / "video.mp4"
        store.get_file(f"{lesson}/720p.mp4", video)
        info = probe(runner, ffprobe, video)
    if (info.width, info.height, info.video_codec, info.audio_codec) != (
        1280,
        720,
        "h264",
        "aac",
    ):
        raise StepError(messages.WRONG_MAIN_TRACK)
    return info


def _check_texts(store: MediaStore, lesson: str) -> None:
    if not _read(store, lesson, "captions.en.vtt").startswith(b"WEBVTT"):
        raise StepError(messages.INVALID.format(name="captions.en.vtt"))
    transcript = _json(store, lesson, "transcript.en.json")
    if (
        not isinstance(transcript, dict)
        or "segments" not in transcript
        or first_problem(b5_validator(), transcript)
        or any(segment_time_errors(transcript))
    ):
        raise StepError(messages.INVALID.format(name="transcript.en.json"))
    if store.exists(f"{lesson}/summary.en.md"):
        if not _read(store, lesson, "summary.en.md").strip():
            raise StepError(messages.INVALID.format(name="summary.en.md"))


def _timed_files(store: MediaStore, lesson: str) -> dict[str, list[Any]]:
    """chapters, slides and cues that exist, each valid against its contract."""
    found: dict[str, list[Any]] = {}
    for kind, validate in (
        ("chapters", validate_chapters),
        ("slides", validate_slides),
        ("cues", validate_cues),
    ):
        if not store.exists(f"{lesson}/{kind}.json"):
            continue
        document = _json(store, lesson, f"{kind}.json")
        if not validate(document).ok:
            raise StepError(messages.INVALID.format(name=f"{kind}.json"))
        found[kind] = document
    for slide in found.get("slides", []):
        if not store.exists(f"{lesson}/{slide['thumb']}"):
            raise StepError(messages.MISSING.format(name=slide["thumb"]))
    return found


def build(
    store: MediaStore,
    lesson: str,
    title: str,
    *,
    runner: Runner,
    ffprobe: str,
    completed_at: str,
) -> Plan:
    """The manifest for a complete lesson; reads only."""
    course, lesson_id = names(lesson)
    for name in REQUIRED:
        if not store.exists(f"{lesson}/{name}"):
            raise StepError(messages.MISSING.format(name=name))
    _check_texts(store, lesson)
    timed = _timed_files(store, lesson)
    info = _main_track(store, lesson, runner, ffprobe)
    if not check_within_duration(info.duration_s, **timed).ok:
        raise StepError(messages.PAST_THE_END.format(duration=info.duration_s))
    tracks: list[dict[str, Any]] = [{"role": "main", "file": "720p.mp4", "height": 720}]
    for role, name, height in OPTIONAL_TRACKS:
        if store.exists(f"{lesson}/{name}"):
            track: dict[str, Any] = {"role": role, "file": name}
            tracks.append(track | ({"height": height} if height else {}))
    document: dict[str, Any] = {
        "schema": "learnops.lesson/v1",
        "course_slug": course,
        "lesson_id": lesson_id,
        "title": title,
        "duration_s": info.duration_s,
        "tracks": tracks,
        "captions": [{"lang": "en", "file": "captions.en.vtt"}],
        "transcript": "transcript.en.json",
        "chapters": "chapters.json",
        "cues": CUES,
        "processing": {
            "pipeline_version": PIPELINE_VERSION,
            "completed_at": completed_at,
        },
    }
    if "slides" in timed:
        document["slides"] = "slides.json"
    if store.exists(f"{lesson}/summary.en.md"):
        document["summary"] = "summary.en.md"
    if not _valid(document):
        raise StepError(messages.MANIFEST_INVALID)
    return Plan(document, write_cues="cues" not in timed)


def _valid(document: Any) -> bool:
    schema = json.loads(
        (CONTRACTS_DIR / "lesson-manifest.v1.schema.json").read_text(encoding="utf-8")
    )
    return Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(
        document
    )


def refuse_published(store: MediaStore, lesson: str) -> None:
    if store.exists(f"{lesson}/{MANIFEST}"):
        raise StepError(messages.PUBLISHED)


def write(store: MediaStore, lesson: str, plan: Plan) -> None:
    """cues.json first if missing, lesson.json last. A failure takes the new cues.json away."""
    refuse_published(store, lesson)
    text = json.dumps(plan.document, indent=2, ensure_ascii=False) + "\n"
    try:
        if plan.write_cues:
            store.put_bytes(f"{lesson}/{CUES}", b"[]\n")
        store.put_bytes(f"{lesson}/{MANIFEST}", text.encode("utf-8"))
    except StorageError:
        if plan.write_cues:
            store.delete(f"{lesson}/{CUES}")
        raise StepError(messages.WRITE_FAILED) from None


def check(store: MediaStore, lesson: str) -> list[str]:
    """Read only: every problem with lesson.json and the files it names."""
    if not store.exists(f"{lesson}/{MANIFEST}"):
        return [messages.CHECK_MISSING]
    try:
        document = _json(store, lesson, MANIFEST)
    except StepError as error:
        return [str(error)]
    if not _valid(document):
        return [messages.INVALID.format(name=MANIFEST)]
    listed = [t["file"] for t in document["tracks"]]
    listed += [c["file"] for c in document["captions"]]
    keys = ("transcript", "chapters", "slides", "cues", "summary")
    listed += [document[k] for k in keys if k in document]
    return [
        messages.MISSING.format(name=name)
        for name in [*listed, "poster.jpg"]
        if not store.exists(f"{lesson}/{name}")
    ]

"""Read the transcript, ask the model for chapters, check them, write chapters.json (FR-V-05).

Retries: model.run() already retries once when the answer breaks the output schema (PRD B5.2).
It cannot see the chapter rules a schema can't express (end after start, ascending order, no
overlap, not past the video length; PRD B6.2), so this step calls run() once more when those
fail. Worst case: 4 model calls (2 runs, each with its own schema retry). Output that breaks the
schema twice is not retried again here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Final

import model_interface as model
from contracts import Issue, check_within_duration, validate_chapters
from contracts.lesson_files import CONTRACTS_DIR
from model_interface.transcript import segment_time_errors
from model_interface.validation import b5_validator, first_problem

from video.chapters import messages
from media_storage.base import MediaStore, NotFoundError, StorageError

TASK: Final = "video_chapters"
TRANSCRIPT_FILE: Final = "transcript.en.json"
CHAPTERS_FILE: Final = "chapters.json"
MANIFEST_FILE: Final = "lesson.json"
TRASH: Final = ".trash"
TRANSCRIPT_MAX_BYTES: Final = (
    50_000_000  # a 90-minute transcript with word timings fits easily
)
RUNS: Final = 2  # one more run when the chapter rules fail
NO_CHAPTERS: Final = Issue(
    code="no_chapters",
    rule="FR-V-05",
    message=messages.NO_CHAPTERS,
    fix_hint=messages.NO_CHAPTERS_HINT,
)

INPUT_SCHEMA: Final = {
    "type": "object",
    "required": ["segments", "duration_s"],
    "additionalProperties": False,
    "properties": {
        "duration_s": {"type": "number", "minimum": 0},
        "segments": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["start", "end", "text"],
                "additionalProperties": False,
                "properties": {
                    "start": {"type": "number", "minimum": 0},
                    "end": {"type": "number", "minimum": 0},
                    "text": {"type": "string", "pattern": "\\S"},
                },
            },
        },
    },
}


def _output_schema() -> dict[str, Any]:
    """{"chapters": <the B6.2 chapters array>}, read from the frozen contract, never copied."""
    contract = json.loads(
        (CONTRACTS_DIR / "chapters.v1.schema.json").read_text(encoding="utf-8")
    )
    return {
        "type": "object",
        "required": ["chapters"],
        "properties": {
            "chapters": {"type": "array", "items": {"$ref": "#/$defs/chapter"}}
        },
        "$defs": contract["$defs"],
    }


def task_spec() -> model.TaskSpec:
    """The registered task, registered on first use so a second import cannot register it twice."""
    try:
        return model.get_task(TASK)
    except model.UnregisteredTask:
        return model.register_task(TASK, INPUT_SCHEMA, _output_schema())


class StepError(Exception):
    """The step stopped; the message says why and what to do, and holds no transcript text."""


def refuse_published(store: MediaStore, lesson: str) -> None:
    """A lesson with lesson.json is published: new AI chapters for it must wait for a mentor's
    approval (C-09, design section 9, the .pending/ flow, not built yet), so nothing is done."""
    if store.exists(f"{lesson}/{MANIFEST_FILE}"):
        raise StepError(
            messages.LESSON_PUBLISHED.format(key=f"{lesson}/{MANIFEST_FILE}")
        )


@dataclass(frozen=True)
class Transcript:
    segments: list[dict[str, Any]]
    duration_s: float


def _refuse_constant(name: str) -> None:
    raise ValueError(name)  # NaN and Infinity are not JSON


def read_transcript(store: MediaStore, lesson: str) -> Transcript:
    key = f"{lesson}/{TRANSCRIPT_FILE}"
    try:
        raw = store.read_bytes(key, max_bytes=TRANSCRIPT_MAX_BYTES)
    except NotFoundError:
        raise StepError(messages.TRANSCRIPT_MISSING.format(key=key)) from None
    except StorageError as error:
        raise StepError(
            messages.TRANSCRIPT_UNREADABLE.format(key=key, detail=error)
        ) from None
    try:
        document = json.loads(raw, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        raise StepError(
            messages.TRANSCRIPT_INVALID.format(key=key, detail="not JSON")
        ) from None
    # The B5 schema accepts a meta record OR a transcript, so insist on the transcript shape.
    if not isinstance(document, dict) or "segments" not in document:
        problem: str | None = "no 'segments'"
    else:
        problem = first_problem(b5_validator(), document)
    if problem is None:
        problem = next(iter(segment_time_errors(document)), None)
    if problem is not None:
        raise StepError(messages.TRANSCRIPT_INVALID.format(key=key, detail=problem))
    return Transcript(document["segments"], document["meta"]["duration_s"])


def model_inputs(segments: list[dict[str, Any]], limit: float) -> dict[str, Any]:
    """What the model gets: segments in time order (B5.4: consumers sort), blank ones left out,
    no word timings. Raises StepError when no segment has text."""
    ordered = sorted(segments, key=lambda s: (s["start"], s["end"]))
    spoken = [
        {"start": s["start"], "end": s["end"], "text": s["text"]}
        for s in ordered
        if s["text"].strip()
    ]
    if not spoken:
        raise StepError(messages.TRANSCRIPT_EMPTY.format(key=TRANSCRIPT_FILE))
    return {"segments": spoken, "duration_s": limit}


def chapter_issues(chapters: object, limit: float | None) -> list[Issue]:
    """The B6.2 rules (libs/contracts), then the length check when a limit is known."""
    report = validate_chapters(chapters)
    if not report.ok or limit is None:
        return list(report.errors)
    return list(check_within_duration(limit, chapters=chapters).errors)  # type: ignore[arg-type]


def draft_chapters(transcript: Transcript, limit: float) -> list[dict[str, Any]]:
    """Valid chapters with only start, end and title; raises StepError or a ModelError."""
    spec = task_spec()
    inputs = model_inputs(transcript.segments, limit)
    issues: list[Issue] = []
    for _ in range(RUNS):
        result = model.run(TASK, inputs, spec.output_schema)
        chapters = [
            {"start": c["start"], "end": c["end"], "title": c["title"]}
            for c in result.data["chapters"]
        ]
        # The contract allows [], but an answer without chapters is no use for a lecture
        # that has speech, so it counts as a broken rule.
        issues = chapter_issues(chapters, limit) if chapters else [NO_CHAPTERS]
        if not issues:
            return chapters
    codes = ", ".join(sorted({issue.code for issue in issues}))
    raise StepError(
        messages.CHAPTERS_BROKEN.format(
            codes=codes, prompt_version=spec.prompt.prompt_version
        )
    )


def trash_key(lesson: str, stamp: str) -> str:
    return f"{TRASH}/{lesson}/chapters.{stamp}.json"


def free_trash_key(store: MediaStore, lesson: str, stamp: str) -> str:
    """A trash key that holds nothing yet: the stamp is only to the second, and a second re-run
    inside it must not overwrite the first backup."""
    key = trash_key(lesson, stamp)
    number = 2
    while store.exists(key):
        key = trash_key(lesson, f"{stamp}-{number}")
        number += 1
    return key


def write_chapters(
    store: MediaStore, lesson: str, chapters: list[dict[str, Any]], stamp: str
) -> str | None:
    """Overwrite chapters.json (design: a step overwrites its own output), after copying the old
    one under .trash/. Returns the trash key, or None on a first run. put_bytes replaces the file
    in one step, so a failed write leaves the old file as it was."""
    target = f"{lesson}/{CHAPTERS_FILE}"
    data = (json.dumps(chapters, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    kept = None
    if store.exists(target):
        kept = free_trash_key(store, lesson, stamp)
        store.put_bytes(kept, store.read_bytes(target))
    store.put_bytes(target, data)
    return kept

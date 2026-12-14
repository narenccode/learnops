"""Read the transcript, ask the model for a summary, write summary.en.md (FR-V-06).

The call shape (task video_summary, input {"segments": [...]}, output {"summary_md": string}) is
PROPOSED: only the 4000-character limit is recorded as agreed. model.run() retries once when the
answer breaks the schema (PRD B5.2); there is no further retry here.

make_summary() records the audit entry (OPS-06) in the caller's database transaction: entry, then
file, then commit. No entry means no file: a failed write rolls the entry back, and a failed commit
puts the earlier file back.
"""

from __future__ import annotations

import re
from contextlib import AbstractContextManager
from typing import Any, Final, Protocol

import model_interface as model
from audit_log import AuditEntry, Connection, record
from audit_log.entry import check as check_entry

from video.chapters import step as chapters
from media_storage.base import MediaStore
from video.summary import messages

TASK: Final = "video_summary"
SUMMARY_FILE: Final = "summary.en.md"
MAX_CHARS: Final = 4000
# HTML, Markdown links and images, and bare web addresses. The prompt forbids them, but spoken
# words can steer a model and the file will later be shown as Markdown.
UNSAFE: Final = re.compile(r"<[a-z/!?]|\]\(|\]:|://|\bwww\.", re.IGNORECASE)

INPUT_SCHEMA: Final = {
    "type": "object",
    "required": ["segments"],
    "additionalProperties": False,
    "properties": {"segments": chapters.INPUT_SCHEMA["properties"]["segments"]},  # type: ignore[index]
}
OUTPUT_SCHEMA: Final = {
    "type": "object",
    "required": ["summary_md"],
    "additionalProperties": False,
    "properties": {
        "summary_md": {"type": "string", "pattern": "\\S", "maxLength": MAX_CHARS}
    },
}


class Database(Connection, Protocol):
    def transaction(self) -> AbstractContextManager[Any]: ...


def audit_entry(lesson: str) -> AuditEntry:
    """A command has no LTI course, so the lesson folder's slugs stand for which course and lesson."""
    parts = lesson.split("/")
    names = ("course", "module", "lesson")
    ids = dict(zip(names, parts[-3:])) if len(parts) >= 3 else {"lesson": parts[-1]}
    return AuditEntry(
        module="video",
        actor="system:video-summary",
        action="summary.write",
        object_ids=ids,
    )


class StepError(Exception):
    """The step stopped; the message says why and what to do, and holds no transcript text."""


def task_spec() -> model.TaskSpec:
    """Registered on first use, so a second import cannot register it twice."""
    try:
        return model.get_task(TASK)
    except model.UnregisteredTask:
        return model.register_task(TASK, INPUT_SCHEMA, OUTPUT_SCHEMA)


def refuse_published(store: MediaStore, lesson: str) -> None:
    """A new AI summary for a published lesson needs a mentor's approval first (C-09)."""
    if store.exists(f"{lesson}/lesson.json"):
        raise StepError(messages.LESSON_PUBLISHED)


def model_inputs(segments: list[dict[str, Any]]) -> dict[str, Any]:
    """Segments in time order, blank ones left out, no word timings."""
    ordered = sorted(segments, key=lambda s: (s["start"], s["end"]))
    spoken = [
        {"start": s["start"], "end": s["end"], "text": s["text"]}
        for s in ordered
        if s["text"].strip()
    ]
    if not spoken:
        raise StepError(messages.TRANSCRIPT_EMPTY)
    return {"segments": spoken}


def read_inputs(store: MediaStore, lesson: str) -> dict[str, Any]:
    try:
        transcript = chapters.read_transcript(store, lesson)
    except chapters.StepError:
        # The chapters step's own message talks about chapters.
        raise StepError(messages.TRANSCRIPT_BAD) from None
    return model_inputs(transcript.segments)


def draft_summary(inputs: dict[str, Any]) -> str:
    spec = task_spec()
    result = model.run(TASK, inputs, spec.output_schema)
    text = str(result.data["summary_md"]).strip()
    if UNSAFE.search(text):
        raise StepError(messages.ANSWER_UNSAFE)
    return text + "\n"


def free_trash_key(store: MediaStore, lesson: str, stamp: str) -> str:
    """The stamp is only to the second, so a second re-run inside it must not overwrite a backup."""
    key, number = f".trash/{lesson}/summary.en.{stamp}.md", 2
    while store.exists(key):
        key = f".trash/{lesson}/summary.en.{stamp}-{number}.md"
        number += 1
    return key


def write_summary(store: MediaStore, lesson: str, text: str, stamp: str) -> str | None:
    """Keep the old file under .trash/, then replace it in one write. Returns the trash key."""
    target = f"{lesson}/{SUMMARY_FILE}"
    kept = None
    if store.exists(target):
        kept = free_trash_key(store, lesson, stamp)
        store.put_bytes(kept, store.read_bytes(target))
    store.put_bytes(target, text.encode("utf-8"))
    return kept


def put_back(store: MediaStore, lesson: str, kept: str | None) -> None:
    """Undo `write_summary`: the earlier file again, or no file. The backup stays in `.trash/`."""
    target = f"{lesson}/{SUMMARY_FILE}"
    try:
        if kept is None:
            store.delete(target)
        else:
            store.put_bytes(target, store.read_bytes(kept))
    except Exception:
        message = (
            messages.DELETE_BY_HAND.format(target=target)
            if kept is None
            else messages.RESTORE_BY_HAND.format(target=target, backup=kept)
        )
        raise StepError(message) from None


def make_summary(
    store: MediaStore, lesson: str, stamp: str, database: Database
) -> str | None:
    """The whole step, audited. Returns the trash key of a replaced file."""
    refuse_published(store, lesson)
    entry = audit_entry(lesson)
    check_entry(
        entry
    )  # before the model: a name the audit log refuses must not cost a call
    text = draft_summary(read_inputs(store, lesson))
    refuse_published(store, lesson)  # published while the model was running
    written = False
    try:
        with database.transaction():
            record(database, entry)
            kept = write_summary(store, lesson, text, stamp)
            written = True
    except BaseException as error:  # Ctrl+C too: no changed file without its entry
        if written:  # the commit itself failed or was interrupted
            put_back(store, lesson, kept)
            if isinstance(error, Exception):
                raise StepError(messages.NOT_RECORDED) from None
        raise
    return kept

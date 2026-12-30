"""Draft the checkpoint questions of a lesson, chapter by chapter (FR-V-14, design 15.2 and 15.5).

Everything is a draft: nothing here approves, publishes or writes `cues.json` (C-09). A chapter whose
drafting fails leaves the others alone. Drafting an approved chapter again, which would also remove
its cue, comes with the approval routes and is refused here.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final, Protocol

from media_paths import MAX_PATH_NUMBER, require_slug, validate_relative_path
from media_storage.base import MediaStore, NotFoundError, StorageError
from model_interface import ModelError
from model_interface.config import ConfigError as ModelConfigError
from model_interface.errors import InvalidOutput as _OutputRefused

from video.chapters import step as chapters_step
from video.checkpoints import cues, step
from video.checkpoints.repository import LessonRecord, Row
from video.checkpoints import draft_messages as messages

FLAG: Final = "FEATURE_CHECKPOINTS"


class DraftError(Exception):
    """The command stops; the message says why and what to do, and holds no lesson text."""


@dataclass(frozen=True)
class Chapter:
    number: int
    start: float
    end: float
    title: str


@dataclass(frozen=True)
class Outcome:
    revision: int
    drafted: tuple[tuple[int, int], ...]  # (chapter, how many questions)
    failed: tuple[tuple[int, str], ...]
    kept: tuple[int, ...]


class Repository(Protocol):
    def lesson(self, course: str, lesson_id: str) -> LessonRecord | None: ...
    def rows_of(self, lesson: LessonRecord) -> list[Row]: ...
    def save_draft(
        self,
        lesson: LessonRecord,
        *,
        revision: int,
        chapter: int,
        start: float,
        end: float,
        title: str,
        idnumber: str,
        questions: list[dict[str, Any]],
    ) -> None: ...
    def remove(self, lesson: LessonRecord, *, dry_run: bool) -> int: ...


def enabled(env: Mapping[str, str]) -> bool:
    return env.get(FLAG, "").strip().lower() == "true"


def split_folder(folder: str) -> tuple[str, str]:
    """`courses/<course>/<module>/<lesson>` into the course slug and the lesson id (B6.3)."""
    parts = folder.split("/")
    try:
        if (
            len(parts) != 4
            or parts[0] != "courses"
            or not validate_relative_path(folder)
        ):
            raise ValueError
        return require_slug(parts[1], "course_slug"), "/".join(parts[2:])
    except ValueError:
        raise DraftError(messages.NOT_A_LESSON) from None


def read_chapters(store: MediaStore, folder: str) -> list[Chapter]:
    key = f"{folder}/{chapters_step.CHAPTERS_FILE}"
    try:
        document = json.loads(store.read_bytes(key))
    except NotFoundError:
        raise DraftError(messages.NO_CHAPTERS_FILE) from None
    except StorageError:
        raise DraftError(messages.STORE_FAILED) from None
    except ValueError:
        raise DraftError(messages.BAD_CHAPTERS_FILE) from None
    issues = chapters_step.chapter_issues(document, None)
    if issues:
        raise DraftError(messages.BAD_CHAPTERS_FILE)
    ordered = sorted(document, key=lambda item: (item["start"], item["end"]))
    if len(ordered) > MAX_PATH_NUMBER:
        raise DraftError(messages.TOO_MANY.format(count=len(ordered)))
    return [
        Chapter(number, float(c["start"]), float(c["end"]), str(c["title"]))
        for number, c in enumerate(ordered, start=1)
    ]


def revision_for(rows: list[Row]) -> int:
    """The revision to draft into: the current one, or the next when everything is stale."""
    if not rows:
        return 1
    live = [row.revision for row in rows if row.state != "stale"]
    return max(live) if live else max(row.revision for row in rows) + 1


def approved_in(rows: list[Row], revision: int) -> set[int]:
    return {r.chapter for r in rows if r.revision == revision and r.state == "approved"}


def targets(chapters: list[Chapter], only: int | None) -> list[Chapter]:
    if only is None:
        return chapters
    if not 1 <= only <= len(chapters):
        raise DraftError(messages.NO_SUCH_CHAPTER.format(count=len(chapters)))
    return [chapters[only - 1]]


def find_lesson(repo: Repository, course: str, lesson_id: str) -> LessonRecord:
    """The lesson's record. It only has to exist: removing checkpoints must work after the lesson
    stopped being approved or ready."""
    record = repo.lesson(course, lesson_id)
    if record is None:
        raise DraftError(messages.NOT_FOUND)
    return record


def check_lesson(repo: Repository, course: str, lesson_id: str) -> LessonRecord:
    """The record of a lesson that questions may be drafted for: ready and approved."""
    record = find_lesson(repo, course, lesson_id)
    if not (record.ready and record.approved):
        raise DraftError(messages.NOT_APPROVED)
    return record


def _as_json(question: Any) -> dict[str, Any]:
    return {
        "question": question.text,
        "correct_answer": question.correct,
        "distractors": list(question.distractors),
        "explanation": question.explanation,
    }


def draft_lesson(
    store: MediaStore,
    repo: Repository,
    record: LessonRecord,
    folder: str,
    lesson_id: str,
    chapters: list[Chapter],
    only: int | None,
    env: Mapping[str, str],
    before_chapter: Callable[[], None] | None = None,
) -> Outcome:
    """One model request per chapter. Each draft is saved on its own, so a stop part-way keeps the
    chapters already done. `before_chapter` runs before each model request: the worker renews its
    lease there, and it can stop the run by raising."""
    count, budget = step.question_count(env), step.input_budget(env)
    transcript = chapters_step.read_transcript(store, folder)
    rows = repo.rows_of(record)
    revision = revision_for(rows)
    approved = approved_in(rows, revision)
    chosen = targets(chapters, only)
    if only is not None and only in approved:
        raise DraftError(messages.CHAPTER_APPROVED.format(number=only))
    drafted: list[tuple[int, int]] = []
    failed: list[tuple[int, str]] = []
    kept: list[int] = []
    for chapter in chosen:
        if chapter.number in approved:
            kept.append(chapter.number)
            continue
        if before_chapter is not None:
            before_chapter()
        try:
            inputs = step.model_inputs(
                transcript.segments,
                start=chapter.start,
                end=chapter.end,
                count=count,
                budget=budget,
            )
            questions = step.draft_questions(inputs)
        except step.StepError as error:
            failed.append((chapter.number, str(error)))
            continue
        except _OutputRefused:
            failed.append((chapter.number, messages.NO_ANSWER))
            continue
        except (ModelError, ModelConfigError) as error:
            # The model or its settings failed for this chapter. Only the type is kept: its text can
            # hold addresses. The other chapters are still tried.
            failed.append(
                (
                    chapter.number,
                    messages.MODEL_FAILED.format(kind=type(error).__name__),
                )
            )
            continue
        repo.save_draft(
            record,
            revision=revision,
            chapter=chapter.number,
            start=chapter.start,
            end=chapter.end,
            title=chapter.title,
            idnumber=cues.idnumber(lesson_id, revision, chapter.number),
            questions=[_as_json(q) for q in questions],
        )
        drafted.append((chapter.number, len(questions)))
    return Outcome(revision, tuple(drafted), tuple(failed), tuple(kept))

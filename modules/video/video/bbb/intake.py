"""One poll: every new recording with a video format is fetched into the store and queued."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Protocol

from media_paths.validation import validate_slug
from media_storage.base import MediaStore, StorageError

from video.bbb import mapping, messages
from video.bbb.client import BbbError, Recording
from video.bbb.repository import MAX_DOWNLOAD_TRIES, Course, Lesson, Repository


class Source(Protocol):
    def recordings(self) -> list[Recording]: ...
    def on_server(self, url: str) -> bool: ...
    def video_file(self, url: str) -> str: ...
    def download(self, url: str, destination: Path) -> None: ...


def _course(repo: Repository, recording: Recording) -> Course | None:
    """The one linked course. Two sites can use the same course id, so two matches are refused."""
    number = mapping.course_id(recording)
    found = repo.courses(number) if number else []
    if len(found) != 1:
        return None
    iss, context_id, shortname = found[0]
    slug = mapping.slug(shortname)
    return Course(iss, context_id, slug) if validate_slug(slug) else None


def poll(
    source: Source,
    repo: Repository,
    store: MediaStore,
    say: Callable[[str], None],
    *,
    dry_run: bool = False,
) -> tuple[int, int]:
    """(queued or would queue, left). Raises BbbError only when the list cannot be read."""
    added = left = 0
    for recording in source.recordings():
        record = recording.record_id
        if (
            not record.isascii()
            or not record.replace("-", "").isalnum()
            or len(record) > 100
        ):
            left += 1
            continue
        lesson = repo.lesson(record)
        if lesson and lesson.state != "uploading":
            continue  # already taken in
        if lesson and lesson.id and repo.gave_up(lesson):
            say(messages.SKIPPED_GIVEN_UP.format(record=record))
            left += 1
            continue
        url = recording.video_url
        if not url or not source.on_server(url):
            say(
                (messages.BAD_ADDRESS if url else messages.NO_VIDEO).format(
                    record=record
                )
            )
            left += 1
            continue
        plan = lesson or _plan(repo, recording)
        if plan is None:
            say(messages.NO_COURSE.format(record=record))
            left += 1
            continue
        if dry_run:
            say(messages.NEW.format(record=record, folder=plan.folder))
            added += 1
            continue
        with repo.claim(record) as mine:
            if not mine:
                continue  # another poll is downloading it
            # Read again: it may have been queued since the first look.
            current = repo.lesson(record)
            if current and current.state != "uploading":
                continue
            plan = current or plan
            if not plan.id:
                made = repo.create(
                    record, plan.course, plan.lesson_id, mapping.title(recording)
                )
                if made is None:
                    say(messages.FULL.format(record=record))
                    left += 1
                    continue
                plan = made
            try:
                _fetch(source, repo, store, plan, record, url)
            except BbbError:
                say(messages.DOWNLOAD_FAILED.format(record=record))
                if repo.failed(plan):
                    say(
                        messages.GAVE_UP.format(record=record, tries=MAX_DOWNLOAD_TRIES)
                    )
                    with suppress(
                        StorageError
                    ):  # a part-written file is never seen by retention
                        store.delete(f"raw/{plan.id}/main.mp4")
                left += 1
                continue
        say(messages.ADDED.format(record=record, folder=plan.folder))
        added += 1
    return added, left


def _plan(repo: Repository, recording: Recording) -> Lesson | None:
    """The lesson this recording would become (no id yet, nothing written)."""
    course = _course(repo, recording)
    if course is None:
        return None
    lesson_id = repo.next_lesson_id(
        course.slug, mapping.cohort(recording), mapping.topic(recording)
    )
    return Lesson("", course, lesson_id, "uploading") if lesson_id else None


def _fetch(
    source: Source,
    repo: Repository,
    store: MediaStore,
    lesson: Lesson,
    record: str,
    url: str,
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder) / "recording.mp4"
        # The address BigBlueButton gives may be a player page; the download needs the file.
        source.download(source.video_file(url), local)
        key = f"raw/{lesson.id}/main.mp4"
        store.put_file(key, local)
        repo.queue(lesson, record, key, local.stat().st_size)

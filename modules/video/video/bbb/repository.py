"""The intake's rows. A lesson is found again by its recording id (`video.lesson.source_ref`).

A new lesson is recorded as `uploading` first; only a finished download adds the file row and the
`process` job, together, with the audit entry. So a failed download is simply tried again.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from audit_log import AuditEntry, record

ACTOR = "system:video-bbb-intake"
PIPELINE_VERSION = "1.0.0"
MAX_ATTEMPTS = 3
MAX_PER_COHORT = 99
MAX_DOWNLOAD_TRIES = 3  # then the recording is given up on, until someone resets it
STUCK_AFTER_HOURS = 24


@dataclass(frozen=True)
class Course:
    iss: str
    lti_context_id: str
    slug: str


@dataclass(frozen=True)
class Lesson:
    id: str
    course: Course
    lesson_id: str
    state: str

    @property
    def folder(self) -> str:
        return f"courses/{self.course.slug}/{self.lesson_id}"


class Repository(Protocol):
    def courses(self, moodle_course_id: int) -> list[tuple[str, str, str]]: ...
    def claim(self, record_id: str) -> AbstractContextManager[bool]: ...
    def lesson(self, record_id: str) -> Lesson | None: ...
    def next_lesson_id(
        self, course_slug: str, cohort: str, topic: str
    ) -> str | None: ...
    def create(
        self, record_id: str, course: Course, lesson_id: str, title: str
    ) -> Lesson | None: ...
    def queue(self, lesson: Lesson, record_id: str, key: str, size: int) -> None: ...
    def failed(self, lesson: Lesson) -> bool: ...
    def gave_up(self, lesson: Lesson) -> bool: ...
    def given_up(self) -> list[tuple[str, str]]: ...
    def stuck(self) -> list[tuple[str, str]]: ...
    def poll_succeeded(self) -> None: ...
    def last_poll(self) -> datetime | None: ...


class PostgresRepository:
    """`db` is an autocommit psycopg connection."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def poll_succeeded(self) -> None:
        """One `bbb_poll` row holds the last successful poll (design section 5), not one row per poll."""
        with self._db.transaction():
            row = self._db.execute(
                "UPDATE video.job SET finished_at = now() WHERE kind = 'bbb_poll' "
                "AND state = 'succeeded' RETURNING id"
            ).fetchone()
            if row is None:
                self._db.execute(
                    "INSERT INTO video.job (kind, state, max_attempts, finished_at) "
                    "VALUES ('bbb_poll', 'succeeded', 1, now())"
                )

    def last_poll(self) -> datetime | None:
        row = self._db.execute(
            "SELECT max(finished_at) FROM video.job WHERE kind = 'bbb_poll' AND state = 'succeeded'"
        ).fetchone()
        finished: datetime | None = row[0]
        return finished

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def claim(self, record_id: str) -> Iterator[bool]:
        """Hold one recording for this poll while it is downloaded; False when another poll has it.
        A session lock: it outlives the transactions inside and ends with the connection."""
        name = (f"video.bbb.record:{record_id}",)
        got = self._db.execute(
            "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", name
        ).fetchone()[0]
        try:
            yield bool(got)
        finally:
            if got:
                with suppress(Exception):  # a lost connection releases it by itself
                    self._db.execute(
                        "SELECT pg_advisory_unlock(hashtextextended(%s, 0))", name
                    )

    def courses(self, moodle_course_id: int) -> list[tuple[str, str, str]]:
        rows = self._db.execute(
            "SELECT iss, lti_context_id, coalesce(course_shortname, '') FROM shared.course_link "
            "WHERE moodle_course_id = %s",
            (moodle_course_id,),
        ).fetchall()
        return [(row[0], row[1], row[2]) for row in rows]

    def lesson(self, record_id: str) -> Lesson | None:
        row = self._db.execute(
            "SELECT id, iss, lti_context_id, course_slug, lesson_id, state FROM video.lesson "
            "WHERE source_ref = %s",
            (record_id,),
        ).fetchone()
        if row is None:
            return None
        return Lesson(str(row[0]), Course(row[1], row[2], row[3]), row[4], row[5])

    def next_lesson_id(self, course_slug: str, cohort: str, topic: str) -> str | None:
        rows = self._db.execute(
            "SELECT lesson_id FROM video.lesson WHERE course_slug = %s AND lesson_id LIKE %s",
            (course_slug, f"live-{cohort}/%"),
        ).fetchall()
        used = [
            int(r[0].split("/")[1][:2])
            for r in rows
            if r[0].split("/")[1][:2].isdigit()
        ]
        number = max(used, default=0) + 1
        return (
            None if number > MAX_PER_COHORT else f"live-{cohort}/{number:02d}-{topic}"
        )

    def create(
        self, record_id: str, course: Course, lesson_id: str, title: str
    ) -> Lesson | None:
        """The number in `lesson_id` is only a preview: it is chosen again here, under a lock, so that
        two polls at once cannot take the same one. None when the cohort folder is full."""
        with self._db.transaction():
            self._db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"video.bbb:{course.slug}",),
            )
            found = self.lesson(record_id)
            if found is not None:  # another poll created it first
                return found
            cohort, name = lesson_id.split("/")
            free = self.next_lesson_id(
                course.slug, cohort.removeprefix("live-"), name.split("-", 1)[1]
            )
            if free is None:
                return None
            lesson_id = free
            row = self._db.execute(
                "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, "
                "source_ref, state) VALUES (%s, %s, %s, %s, %s, 'bbb', %s, 'uploading') RETURNING id",
                (
                    course.slug,
                    lesson_id,
                    course.lti_context_id,
                    course.iss,
                    title,
                    record_id,
                ),
            ).fetchone()
            lesson = Lesson(str(row[0]), course, lesson_id, "uploading")
            self._audit("lesson.create", lesson)
        return lesson

    def queue(self, lesson: Lesson, record_id: str, key: str, size: int) -> None:
        with self._db.transaction():
            moved = self._db.execute(
                "UPDATE video.lesson SET state = 'queued' WHERE id = %s AND state = 'uploading' "
                "RETURNING id",
                (lesson.id,),
            ).fetchone()
            if moved is None:  # another run queued it first
                return
            self._db.execute(
                "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, offset_bytes, "
                "storage_key, state, iss, lti_context_id, completed_at) "
                "VALUES (%s, %s, 'main', %s, %s, %s, 'complete', %s, %s, now())",
                (lesson.id, f"bbb:{record_id}", size, size, key, lesson.course.iss,
                 lesson.course.lti_context_id),
            )  # fmt: skip
            self._db.execute(  # a failed attempt before is over
                "UPDATE video.job SET state = 'succeeded', finished_at = now() "
                "WHERE lesson_id = %s AND kind = 'bbb_intake'",
                (lesson.id,),
            )
            self._db.execute(
                "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
                "VALUES (%s, 'process', 'queued', %s, %s)",
                (lesson.id, PIPELINE_VERSION, MAX_ATTEMPTS),
            )
            self._audit("lesson.queue", lesson)

    def failed(self, lesson: Lesson) -> bool:
        """Count one failed download in the recording's `bbb_intake` job row; True once it has used
        `MAX_DOWNLOAD_TRIES` and is given up on (state `failed`). A worker never claims this kind."""
        with self._db.transaction():
            row = self._db.execute(
                "UPDATE video.job SET attempts = attempts + 1, error_code = 'download_failed', "
                "state = CASE WHEN attempts + 1 >= max_attempts THEN 'failed' ELSE 'queued' END, "
                "finished_at = CASE WHEN attempts + 1 >= max_attempts THEN now() END "
                "WHERE lesson_id = %s AND kind = 'bbb_intake' RETURNING state",
                (lesson.id,),
            ).fetchone()
            if row is None:
                row = self._db.execute(
                    "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, attempts, "
                    "max_attempts, error_code) VALUES (%s, 'bbb_intake', "
                    "CASE WHEN 1 >= %s THEN 'failed' ELSE 'queued' END, %s, 1, %s, 'download_failed') "
                    "RETURNING state",
                    (
                        lesson.id,
                        MAX_DOWNLOAD_TRIES,
                        PIPELINE_VERSION,
                        MAX_DOWNLOAD_TRIES,
                    ),
                ).fetchone()
        return bool(row[0] == "failed")

    def gave_up(self, lesson: Lesson) -> bool:
        return (
            self._db.execute(
                "SELECT 1 FROM video.job WHERE lesson_id = %s AND kind = 'bbb_intake' "
                "AND state = 'failed'",
                (lesson.id,),
            ).fetchone()
            is not None
        )

    def given_up(self) -> list[tuple[str, str]]:
        """(recording id, lesson folder) of every recording given up on."""
        rows = self._db.execute(
            "SELECT l.source_ref, l.course_slug, l.lesson_id FROM video.lesson l "
            "JOIN video.job j ON j.lesson_id = l.id AND j.kind = 'bbb_intake' AND j.state = 'failed' "
            "WHERE l.state = 'uploading' ORDER BY l.created_at"
        ).fetchall()
        return [(r[0], f"courses/{r[1]}/{r[2]}") for r in rows]

    def stuck(self) -> list[tuple[str, str]]:
        """Lessons left `uploading` for more than a day that are not given up on: a download that
        was interrupted and whose recording may be gone from BigBlueButton."""
        rows = self._db.execute(
            "SELECT l.source_ref, l.course_slug, l.lesson_id FROM video.lesson l "
            "WHERE l.kind = 'bbb' AND l.state = 'uploading' "
            "AND l.created_at < now() - make_interval(hours => %s) "
            "AND NOT EXISTS (SELECT 1 FROM video.job j WHERE j.lesson_id = l.id "
            "AND j.kind = 'bbb_intake' AND j.state = 'failed') ORDER BY l.created_at",
            (STUCK_AFTER_HOURS,),
        ).fetchall()
        return [(r[0], f"courses/{r[1]}/{r[2]}") for r in rows]

    def _audit(self, action: str, lesson: Lesson) -> None:
        record(
            self._db,
            AuditEntry(
                module="video",
                actor=ACTOR,
                action=action,
                iss=lesson.course.iss,
                lti_context_id=lesson.course.lti_context_id,
                object_ids={"lesson": lesson.id},
            ),
        )

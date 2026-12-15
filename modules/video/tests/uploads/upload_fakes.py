"""Fakes shared by the upload tests: a session source and an in-memory upload table."""

from __future__ import annotations

import base64

from gateway_session import AccessRefused, Principal
from lti.gateway.csrf import csrf_token
from video.uploads.access import LessonRef, UploadRef

BASE = "https://gateway.invalid"
ISS = "https://moodle.invalid"
LESSON = "11111111-1111-1111-1111-111111111111"
MENTOR = Principal(ISS, "7", "mentor", "42", None)
OTHER_MENTOR = Principal(ISS, "8", "mentor", "43", None)
ADMIN = Principal(ISS, "1", "administrator", "99", None)
FOREIGN_ADMIN = Principal("https://other.invalid", "1", "administrator", "99", None)
COOKIE = "abc"
CSRF = {"X-LearnOps-CSRF": csrf_token(COOKIE), "Origin": BASE}


class Sessions:
    def __init__(self, who: Principal = MENTOR) -> None:
        self.who = who

    def session(self, cookie: str) -> Principal:
        if cookie != COOKIE:
            raise AccessRefused(401, "session_ended", "ended")
        return self.who


class FakeUploads:
    """Behaves like PostgresUploads for one lesson of course 42."""

    def __init__(self, state: str = "uploading") -> None:
        self.lessons = {LESSON: LessonRef(LESSON, ISS, "42", state)}
        self.rows: dict[str, UploadRef] = {}
        self.sizes: dict[str, int] = {}
        self.offsets: dict[str, int] = {}
        self.finished: dict[str, str] = {}

    def lesson(self, lesson_id: str) -> LessonRef | None:
        return self.lessons.get(lesson_id)

    def by_tus(self, tus_id: str) -> UploadRef | None:
        return self.rows.get(tus_id)

    def start(
        self, who: Principal, lesson_id: str, role: str, size: int, tus_id: str
    ) -> bool:
        if any(
            r.lesson_id == lesson_id and r.role == role and r.state != "aborted"
            for r in self.rows.values()
        ):
            return False
        self.rows[tus_id] = UploadRef(
            tus_id, lesson_id, role, ISS, who.sub, "42", "in_progress"
        )
        self.sizes[tus_id] = size
        return True

    def touch(self, tus_id: str, offset: int) -> None:
        self.offsets[tus_id] = offset

    def finish(self, tus_id: str, key: str) -> bool:
        row = self.rows[tus_id]
        if (
            row.state != "in_progress"
        ):  # like the real update: only an upload still in progress
            return False
        self.rows[tus_id] = UploadRef(
            row.id,
            row.lesson_id,
            row.role,
            row.iss,
            row.sub,
            row.context_id,
            "complete",
        )
        self.finished[tus_id] = key
        return True

    def file_owned(self, key: str, except_tus: str) -> bool:
        return any(
            tus != except_tus
            and self.rows[tus].state == "complete"
            and self.finished.get(tus) == key
            for tus in self.finished
            if tus in self.rows
        )

    def abort(self, tus_id: str) -> None:
        row = self.rows.get(tus_id)
        if row and row.state == "in_progress":
            self.rows[tus_id] = UploadRef(
                row.id,
                row.lesson_id,
                row.role,
                row.iss,
                row.sub,
                row.context_id,
                "aborted",
            )


def metadata(**pairs: str) -> str:
    return ",".join(
        f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in pairs.items()
    )

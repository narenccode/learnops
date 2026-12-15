"""Who may start, resume or stop an upload (SEC-02, design section 5, "Resuming an upload").

A mentor works within the course context of the session; an administrator sees every course of the
same platform (`iss`). Everything else is refused, and a refused resume looks like a missing upload so
that no one learns another person's upload exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from gateway_session import Principal

ADMINISTRATOR: Final = "administrator"
MENTOR: Final = "mentor"
ROLES: Final = ("main", "camera", "screen")


@dataclass(frozen=True)
class LessonRef:
    id: str
    iss: str
    context_id: str
    state: str


@dataclass(frozen=True)
class UploadRef:
    id: str
    lesson_id: str
    role: str
    iss: str
    sub: str | None
    context_id: str
    state: str


def may_create(who: Principal, lesson: LessonRef | None) -> bool:
    """Start an upload for this lesson."""
    if lesson is None or who.iss != lesson.iss:
        return False
    if who.role == ADMINISTRATOR:
        return True
    return who.role == MENTOR and who.context_id == lesson.context_id


def may_use(who: Principal, upload: UploadRef | None) -> bool:
    """Resume, look at or stop this upload."""
    if upload is None or who.iss != upload.iss:
        return False
    if who.role == ADMINISTRATOR:
        return True
    return (
        who.role == MENTOR
        and who.sub == upload.sub
        and who.context_id == upload.context_id
    )

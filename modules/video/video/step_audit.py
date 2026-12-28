"""The audit entry of a command that writes into a lesson folder (OPS-06).

It is recorded and committed **before** the command writes: without an entry nothing changes. So the
entry says a run was started; the job table says how it ended.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from audit_log import AuditEntry, record
from audit_log.entry import check

from video import messages


class NotRecorded(Exception):
    """Nothing may be written; the text says why and what to do."""


def _connect(url: str) -> Any:
    import psycopg  # only a real run needs the driver

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def _ids(folder: Sequence[str]) -> dict[str, int | str]:
    """A command has no LTI course, so the folder's slugs stand for which course and lesson."""
    if len(folder) >= 4 and folder[-4] == "courses":
        return dict(zip(("course", "module", "lesson"), folder[-3:], strict=True))
    return {"folder": "outside-courses"}


def record_start(env: Mapping[str, str], step: str, folder: Sequence[str]) -> None:
    """`folder` is the lesson folder's parts, for example ["courses", "c", "01-m", "01-l"]."""
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if not url:
        raise NotRecorded(messages.AUDIT_NOT_SET)
    entry = AuditEntry(
        module="video",
        actor=f"system:video-{step}",
        action=f"{step}.start",
        object_ids=_ids(folder),
    )
    try:
        check(entry)
        database = _connect(url)
        try:
            with database.transaction():
                record(database, entry)
        finally:
            database.close()
    except Exception as error:
        # A driver's text can hold the address and password, so only the type is shown.
        raise NotRecorded(
            messages.AUDIT_UNAVAILABLE.format(error=type(error).__name__)
        ) from None

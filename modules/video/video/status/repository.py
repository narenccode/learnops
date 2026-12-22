"""The status queries on `video.lesson`, `video.job` and `video.step`.

Every query is bound to one platform and course, so one course can never read or retry another's.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from contextlib import AbstractContextManager
from typing import Any, Protocol

from audit_log import AuditEntry, record
from gateway_session import Principal

import logging

from media_storage.base import MediaStore, StorageError
from media_storage.config import StorageConfigError
from video.status.extras import read_extras
from video.snippet.core import usable_base

log = logging.getLogger("video.status")

_LESSONS = (
    "SELECT l.id, l.lesson_id, l.title, l.state, j.id, j.error_message, "
    "(SELECT s.name FROM video.step s WHERE s.job_id = j.id AND s.state = 'running' LIMIT 1), "
    "(SELECT s.name FROM video.step s WHERE s.job_id = j.id AND s.state = 'failed' "
    "ORDER BY s.finished_at DESC LIMIT 1) "
    "FROM video.lesson l LEFT JOIN LATERAL (SELECT id, error_message FROM video.job "
    "WHERE lesson_id = l.id AND kind IN ('process', 'reprocess') ORDER BY created_at DESC LIMIT 1) j "
    "ON true WHERE l.iss = %s AND l.lti_context_id = %s AND l.removed_at IS NULL "
)


class Lessons(Protocol):
    def list(self, who: Principal) -> list[dict[str, Any]]: ...

    def get(self, who: Principal, lesson_id: str) -> dict[str, Any] | None: ...

    def retry(self, who: Principal, lesson_id: str) -> bool: ...

    def bbb_last_poll(self) -> datetime | None: ...


def _view(row: Any) -> dict[str, Any]:
    failed = row[3] == "failed"
    return {
        "id": str(row[0]),
        "lesson": row[1],
        "title": row[2],
        "state": row[3],
        "current_step": row[6],
        "failed_step": row[7] if failed else None,
        "error": row[5] if failed else None,
    }


class PostgresLessons:
    """`connect` opens an autocommit connection; one is used per call."""

    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Any]],
        store: MediaStore | Callable[[], MediaStore] | None = None,
        media_base: str = "",
    ) -> None:
        self._connect = connect
        self._open_store = store
        self.media_base = usable_base(
            media_base
        )  # "" when unset or not a plain https address
        self._opened: MediaStore | None = None

    def _media(self) -> MediaStore | None:
        """Opened on first use, so the list works where no media folder is set up."""
        if self._opened is None and self._open_store is not None:
            opened = self._open_store
            self._opened = opened() if callable(opened) else opened
        return self._opened

    def list(self, who: Principal) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                _LESSONS + "ORDER BY l.lesson_id", (who.iss, who.context_id)
            ).fetchall()
        return [_view(row) for row in rows]

    def bbb_last_poll(self) -> datetime | None:
        """When the BigBlueButton poller last finished a poll without error (the one `bbb_poll` row
        the poller keeps, design section 5); None before the first one."""
        with self._connect() as db:
            row = db.execute(
                "SELECT max(finished_at) FROM video.job "
                "WHERE kind = 'bbb_poll' AND state = 'succeeded'"
            ).fetchone()
        polled: datetime | None = row[0]
        return polled

    def get(self, who: Principal, lesson_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                _LESSONS + "AND l.id = %s", (who.iss, who.context_id, lesson_id)
            ).fetchone()
            if row is None:
                return None
            steps = db.execute(
                "SELECT name, state, attempts, error_message FROM video.step "
                "WHERE job_id = %s ORDER BY started_at",
                (row[4],),
            ).fetchall()
            review = db.execute(
                "SELECT course_slug, review_state, pending_pipeline_version IS NOT NULL "
                "FROM video.lesson WHERE id = %s",
                (lesson_id,),
            ).fetchone()
        keys = ("name", "state", "attempts", "error")
        course, review_state, waiting = review
        extras: dict[str, Any] = {
            "chapters": [],
            "slides": [],
            "captions_preview": [],
            "summary": "",
        }
        try:
            store = self._media()
        except (StorageConfigError, StorageError, OSError):
            # The media store is optional here: the database's details still answer and the lists stay
            # empty. Only a fixed event name is logged; the error's text can hold a path or an address.
            log.warning("status.media_unavailable", extra={"action": "lesson.detail"})
            store = None
        if (
            store is not None
        ):  # the served (approved or first-run) folder, never `.pending/`
            extras = read_extras(store, f"courses/{course}/{row[1]}")
        return {
            **_view(row),
            # The page builds each address as media_base_url + "/" + folder + "/" + a relative path.
            "folder": f"courses/{course}/{row[1]}",
            "media_base_url": self.media_base,
            "steps": [dict(zip(keys, step, strict=True)) for step in steps],
            "review_state": review_state,
            "has_pending": waiting,
            **extras,
        }

    def retry(self, who: Principal, lesson_id: str) -> bool:
        """Queue a failed lesson's last job again, with its audit entry. False if it has not failed."""
        with self._connect() as db, db.transaction():
            # Lock the lesson first; change nothing until there is a failed job to queue.
            row = db.execute(
                "SELECT id FROM video.lesson WHERE id = %s AND iss = %s AND lti_context_id = %s "
                "AND state = 'failed' AND removed_at IS NULL FOR UPDATE",
                (lesson_id, who.iss, who.context_id),
            ).fetchone()
            if row is None:
                return False
            job = db.execute(
                "UPDATE video.job SET state = 'queued', attempts = 0, run_after = now(), "
                "error_message = NULL, finished_at = NULL WHERE id = (SELECT id FROM video.job "
                "WHERE lesson_id = %s AND kind IN ('process', 'reprocess') ORDER BY created_at DESC LIMIT 1) "
                "AND state = 'failed' RETURNING id",
                (lesson_id,),
            ).fetchone()
            if job is None:
                return False
            db.execute(
                "UPDATE video.lesson SET state = 'queued' WHERE id = %s", (lesson_id,)
            )
            record(
                db,
                AuditEntry(
                    module="video",
                    actor=who.sub,
                    action="job.retry_requested",
                    iss=who.iss,
                    lti_context_id=who.context_id,
                    object_ids={"lesson": lesson_id, "job": str(job[0])},
                ),
            )
        return True

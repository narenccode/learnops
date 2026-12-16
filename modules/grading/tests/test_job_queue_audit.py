"""Audit the final expired lease as the queue marks it failed (OPS-06)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from grading.jobs.queue import EXHAUSTED, JobQueue, QueueSettings

JOB_ID = uuid.UUID("e181e75b-680e-4c24-a04a-b351ef9a095b")


class Cursor:
    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._row


class Database:
    def __init__(self) -> None:
        self.transactions = 0
        self.selects = 0
        self.updates: list[tuple[int, tuple[Any, ...]]] = []
        self.audit_rows: list[tuple[int, tuple[Any, ...]]] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.transactions += 1
        yield

    def execute(self, query: str, params: Any = None) -> Cursor:
        if query.startswith("SELECT id, status, attempts, max_attempts"):
            self.selects += 1
            if self.selects == 1:
                return Cursor((JOB_ID, "running", 3, 3, "fetch", "moodle53", 6))
            return Cursor(None)
        if query.startswith("UPDATE grading.job SET status = %s"):
            self.updates.append((self.transactions, params))
            return Cursor(None)
        if query.startswith("INSERT INTO shared.audit_log"):
            self.audit_rows.append((self.transactions, params))
            return Cursor(None)
        raise AssertionError(f"unexpected SQL: {query}")


def test_attempts_exhaustion_writes_the_failure_audit_with_the_state_change() -> None:
    database = Database()
    queue = JobQueue(database, QueueSettings())  # type: ignore[arg-type]

    assert queue.claim("fetch@tools-1#attempt", ["fetch"]) is None

    assert database.updates == [(1, ("failed", EXHAUSTED, JOB_ID))]
    assert len(database.audit_rows) == 1
    transaction, parameters = database.audit_rows[0]
    assert transaction == database.updates[0][0]
    assert parameters[:5] == (
        "grading",
        "system:grading-fetch",
        "job.failed",
        None,
        None,
    )
    assert json.loads(parameters[5]) == {
        "attempt": 3,
        "course": 6,
        "error": "attempts_exhausted",
        "job": str(JOB_ID),
        "site": "moodle53",
    }

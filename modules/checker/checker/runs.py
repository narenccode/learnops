"""Stored check runs, in `checker.run` (PRD §C2.5; checker design §5.1).

A web run belongs to one course of one Moodle and is read only with both (SEC-02). The web service
queues a run and a worker claims it: a check never runs inside a web request (OPS-10). Findings name
course items, never people.

Every function takes an open psycopg connection in autocommit mode.
"""

from __future__ import annotations

import datetime
import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_args
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from . import __version__, messages

Kind = Literal["package", "mbz"]
Status = Literal["queued", "running", "succeeded", "failed", "cancelled"]

# The name an upload gets inside CHECKER_UPLOAD_DIR: never a path (PRD C-08, SEC-05).
UPLOAD_NAME = re.compile(r"(?!\.{1,2}\Z)[A-Za-z0-9._-]+\Z")

NAME_LIMIT = 255  # as long as a file name can be on the usual file systems
LIST_LIMIT = 100

_COLUMNS = (
    "id, input, status, version, run_date, results, lti_iss, lti_context, "
    "started_by_sub, created_at"
)


class RunNotRunning(Exception):
    """Only a run that a worker has claimed can be ended."""


@dataclass(frozen=True)
class Source:
    """What is checked: the name the mentor knows it by, and where the upload waits."""

    kind: Kind
    name: str
    upload: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in get_args(Kind):
            raise ValueError(messages.RUN_KIND)
        if self.name in ("", ".", "..") or "/" in self.name or "\\" in self.name:
            raise ValueError(messages.RUN_NAME)
        # Control and format characters (line breaks, escapes, right-to-left override) can disguise
        # a name where it is shown or logged.
        if len(self.name) > NAME_LIMIT or any(
            unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp")
            for c in self.name
        ):
            raise ValueError(messages.RUN_NAME)
        if self.upload is not None and not UPLOAD_NAME.match(self.upload):
            raise ValueError(messages.RUN_UPLOAD)


@dataclass(frozen=True)
class Owner:
    """The course and the mentor of a web run, from the LTI session (B3 §6)."""

    iss: str
    context_id: str
    sub: str

    def __post_init__(self) -> None:
        if not (self.iss and self.context_id and self.sub):
            raise ValueError(messages.RUN_OWNER)


@dataclass(frozen=True)
class Run:
    id: UUID
    source: Source
    status: Status
    version: str
    run_date: datetime.date
    results: Mapping[str, Any] | None
    owner: Owner | None  # None for a run that no course may see
    created_at: datetime.datetime


def create(
    connection: psycopg.Connection[Any],
    source: Source,
    run_date: datetime.date,
    owner: Owner | None = None,
) -> UUID:
    given = {"kind": source.kind, "name": source.name, "upload": source.upload}
    row = connection.execute(
        "INSERT INTO checker.run "
        "(input, version, run_date, lti_iss, lti_context, started_by_sub) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (
            Jsonb(given),
            __version__,
            run_date,
            owner.iss if owner else None,
            owner.context_id if owner else None,
            owner.sub if owner else None,
        ),
    ).fetchone()
    assert row is not None  # INSERT ... RETURNING always returns the row
    run_id: UUID = row[0]
    return run_id


def get_for_course(
    connection: psycopg.Connection[Any], run_id: UUID, *, iss: str, context_id: str
) -> Run | None:
    """None both for an unknown run and for another course's, so neither can be told apart."""
    row = connection.execute(
        f"SELECT {_COLUMNS} FROM checker.run "  # noqa: S608 - fixed column names
        "WHERE id = %s AND lti_iss = %s AND lti_context = %s",
        (run_id, iss, context_id),
    ).fetchone()
    return None if row is None else _run(row)


def list_for_course(
    connection: psycopg.Connection[Any], *, iss: str, context_id: str, limit: int = 20
) -> list[Run]:
    """The course's newest runs first."""
    if not 1 <= limit <= LIST_LIMIT:
        raise ValueError(messages.RUN_LIMIT.format(limit=LIST_LIMIT))
    rows = connection.execute(
        f"SELECT {_COLUMNS} FROM checker.run "  # noqa: S608 - fixed column names
        "WHERE lti_iss = %s AND lti_context = %s ORDER BY created_at DESC, id LIMIT %s",
        (iss, context_id, limit),
    ).fetchall()
    return [_run(row) for row in rows]


def waiting_uploads(connection: psycopg.Connection[Any]) -> set[str]:
    """The upload names that queued and running runs still need."""
    rows = connection.execute(
        "SELECT input->>'upload' FROM checker.run "
        "WHERE status IN ('queued', 'running') AND input->>'upload' IS NOT NULL"
    ).fetchall()
    return {row[0] for row in rows}


def claim_next(connection: psycopg.Connection[Any]) -> Run | None:
    """Mark the oldest queued run as running and return it. Two workers never get the same one."""
    row = connection.execute(
        "UPDATE checker.run SET status = 'running' WHERE id = ("  # noqa: S608 - fixed names
        "SELECT id FROM checker.run WHERE status = 'queued' "
        "ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1"
        f") RETURNING {_COLUMNS}"
    ).fetchone()
    return None if row is None else _run(row)


def end(
    connection: psycopg.Connection[Any],
    run_id: UUID,
    status: Literal["succeeded", "failed"],
    results: Mapping[str, Any] | None,
) -> None:
    """`succeeded` means the checker ran, whatever it found; `failed` that it could not run."""
    # Refused here, before the run is touched, so the worker can still end it as failed.
    if status == "succeeded" and results is None:
        raise ValueError(messages.RUN_RESULTS)
    if results is not None:
        try:
            json.dumps(dict(results), allow_nan=False)
        except (TypeError, ValueError, RecursionError):
            raise ValueError(messages.RUN_RESULTS) from None
    cursor = connection.execute(
        "UPDATE checker.run SET status = %s, results = %s "
        "WHERE id = %s AND status = 'running'",
        (status, None if results is None else Jsonb(dict(results)), run_id),
    )
    if cursor.rowcount != 1:
        raise RunNotRunning(messages.RUN_NOT_RUNNING.format(run_id=run_id))


def _run(row: tuple[Any, ...]) -> Run:
    run_id, given, status, version, run_date, results, iss, context_id, sub, at = row
    owner = None if iss is None else Owner(iss=iss, context_id=context_id, sub=sub)
    source = Source(given["kind"], given["name"], given.get("upload"))
    return Run(run_id, source, status, version, run_date, results, owner, at)

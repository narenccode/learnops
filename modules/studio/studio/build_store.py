"""Asking for a build and reading builds (PRD FR-S-06, FR-S-09, FR-S-10; Studio design section 6).

The rows of `studio.build` are the queue: a request adds one `queued` row, and the worker (`builds.py`)
takes it from there. This module is the web service's side of that table. It adds a row, reads rows with
the version and the course they belong to, and copies a generated file out of the store after checking it
against the SHA-256 the worker saved with it.

Every function takes an open psycopg connection, as the functions of `package_store.py` do.
"""

from __future__ import annotations

import datetime
import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from media_storage.base import MediaStore, NotFoundError, StorageError
from psycopg import errors as pg_errors

from studio import messages
from studio.package_store import Author, PackageStoreError

# A history is read a page at a time (FR-S-09: any earlier build can be reached, however many there are).
# The page a request gets when it names no size, and the largest page it may ask for.
HISTORY_PAGE = 50
HISTORY_MAX_PAGE = 200
# A restore message is the harness's own text; it is shown as text and cut to a sentence or two.
MAX_RESTORE_MESSAGE = 1000
_CHUNK = 1024 * 1024

# One lock per version and mode, held until the transaction ends: two requests that arrive together take
# it one after the other, so the second one sees the row of the first. The lock is a function call, so
# the web service's account needs no right on any table for it.
_LOCK = "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))"
_OPEN = (
    "SELECT id FROM studio.build WHERE package_version_id = %s AND mode = %s "
    "AND state IN ('queued', 'running') ORDER BY created_at, id LIMIT 1"
)
_INSERT = (
    "INSERT INTO studio.build (package_version_id, mode, requested_by_iss, requested_by_sub) "
    "VALUES (%s, %s, %s, %s) RETURNING id"
)
_SELECT = (
    "SELECT b.id, p.id, p.course_link_id, v.version_no, v.content_hash, b.mode, b.state, "
    "b.restore_state, b.result, b.restore_result, b.mbz_path, b.mbz_sha256, b.created_at, b.finished_at "
    "FROM studio.build b "
    "JOIN studio.package_version v ON v.id = b.package_version_id "
    "JOIN studio.package p ON p.id = v.package_id "
)


@dataclass(frozen=True)
class Build:
    """One build: what it was made from, how it went, and (inside the service only) where its file is."""

    id: UUID
    package_id: UUID
    course_link_id: UUID
    version_number: int
    content_hash: str  # the SHA-256 of the package version it was made from
    mode: str
    state: str  # queued, running, generated or failed
    restore_state: (
        str  # pending, passed or failed: only the harness proves a file restores
    )
    reasons: tuple[str, ...]  # why a build failed, as sentences for the mentor
    restore_message: str | None
    size_bytes: int | None
    mbz_path: str | None
    mbz_sha256: str | None  # the SHA-256 of the file
    created_at: datetime.datetime
    finished_at: datetime.datetime | None


@dataclass(frozen=True)
class BuildPage:
    """One page of a package's builds, newest first, and where the next page starts.

    `next_before` is the id of the last build on this page when older builds remain, else None: pass it back
    as `before` to read on."""

    builds: list[Build]
    next_before: UUID | None


@contextmanager
def _database() -> Iterator[None]:
    try:
        yield
    except psycopg.Error:
        raise PackageStoreError(
            "database_unavailable", messages.BUILD_DATABASE_FAILED
        ) from None


def request_build(
    connection: psycopg.Connection[Any],
    version_id: UUID,
    mode: str,
    author: Author,
    *,
    before_commit: Callable[[psycopg.Connection[Any], UUID], None] | None = None,
) -> tuple[UUID, bool]:
    """Queue a build of the version, or give back the one already queued or running for it.

    Returns the build's id and whether this call added it. `before_commit(connection, build_id)` runs in
    the transaction after the insert, and only when a row was added; if it raises, nothing is added."""
    try:
        with connection.transaction():
            connection.execute(_LOCK, (f"studio.build:{version_id}:{mode}",))
            waiting = connection.execute(_OPEN, (version_id, mode)).fetchone()
            if waiting is not None:
                return UUID(str(waiting[0])), False
            row = connection.execute(
                _INSERT, (version_id, mode, author.iss, author.sub)
            ).fetchone()
            assert row is not None  # an INSERT ... RETURNING gives its row
            build_id = UUID(str(row[0]))
            if before_commit is not None:
                before_commit(connection, build_id)
            return build_id, True
    except PackageStoreError:
        raise  # the hook refused before the commit: nothing was added
    except pg_errors.ForeignKeyViolation:
        raise PackageStoreError("not_found", messages.STORE_NOT_FOUND) from None
    except psycopg.Error:
        raise PackageStoreError(
            "database_unavailable", messages.BUILD_DATABASE_FAILED
        ) from None


def find_build(connection: psycopg.Connection[Any], build_id: UUID) -> Build | None:
    """The build whatever its course, or None for an unknown id.

    Only for a caller that then checks the course itself (FR-S-10): the routes answer 403 for another
    course's build and 404 for an unknown one."""
    with _database():
        row = connection.execute(_SELECT + "WHERE b.id = %s", (build_id,)).fetchone()
    return None if row is None else _build(row)


# The place a cursor names: the time and id of one build of this package. Both are in the order, so two builds
# made in the same instant are each reached once.
_CURSOR = (
    "SELECT b.created_at, b.id FROM studio.build b "
    "JOIN studio.package_version v ON v.id = b.package_version_id "
    "WHERE b.id = %s AND v.package_id = %s"
)


def list_builds(
    connection: psycopg.Connection[Any],
    package_id: UUID,
    *,
    before: UUID | None = None,
    limit: int = HISTORY_PAGE,
) -> BuildPage:
    """A page of the builds of a package, newest first (FR-S-09: any earlier one can be reached).

    `before` is the `next_before` of the page before: the page starts after that build. A `before` that is not
    a build of this package is `bad_cursor`. `limit` is 1 to HISTORY_MAX_PAGE; the routes check it first."""
    if not 1 <= limit <= HISTORY_MAX_PAGE:
        raise ValueError(f"limit must be 1 to {HISTORY_MAX_PAGE}, not {limit}")
    with _database():
        if before is None:
            rows = connection.execute(
                _SELECT
                + "WHERE p.id = %s ORDER BY b.created_at DESC, b.id DESC LIMIT %s",
                (package_id, limit + 1),
            ).fetchall()
        else:
            place = connection.execute(_CURSOR, (before, package_id)).fetchone()
            if place is None:
                raise PackageStoreError("bad_cursor", messages.BUILD_BAD_CURSOR)
            rows = connection.execute(
                _SELECT + "WHERE p.id = %s AND (b.created_at, b.id) < (%s, %s) "
                "ORDER BY b.created_at DESC, b.id DESC LIMIT %s",
                (package_id, place[0], place[1], limit + 1),
            ).fetchall()
    builds = [_build(row) for row in rows[:limit]]
    # One row beyond the page tells whether anything older is left.
    more = len(rows) > limit
    return BuildPage(builds=builds, next_before=builds[-1].id if more else None)


def read_build_file(store: MediaStore, build: Build, destination: Path) -> None:
    """Copy the file of a generated build to `destination`, checked against the hash saved with it.

    A file changed or damaged on disk is never handed out: it is removed from `destination` and the error
    is `storage_failed`."""
    if build.mbz_path is None or build.mbz_sha256 is None:
        raise PackageStoreError("not_found", messages.STORE_NOT_FOUND)
    try:
        store.get_file(build.mbz_path, destination)
    except (NotFoundError, StorageError):
        destination.unlink(missing_ok=True)
        raise PackageStoreError(
            "storage_failed", messages.BUILD_FILE_UNREADABLE
        ) from None
    digest = hashlib.sha256()
    with destination.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    if digest.hexdigest() != build.mbz_sha256:
        destination.unlink()
        raise PackageStoreError("storage_failed", messages.BUILD_FILE_CHANGED)


def _build(row: tuple[Any, ...]) -> Build:
    (
        build_id,
        package_id,
        link_id,
        number,
        content_hash,
        mode,
        state,
        restore_state,
        result,
        restore_result,
        mbz_path,
        mbz_sha256,
        created_at,
        finished_at,
    ) = row
    return Build(
        id=build_id,
        package_id=package_id,
        course_link_id=link_id,
        version_number=number,
        content_hash=content_hash,
        mode=mode,
        state=state,
        restore_state=restore_state,
        reasons=_reasons(result),
        restore_message=_restore_message(restore_result),
        size_bytes=_size(result),
        mbz_path=mbz_path,
        mbz_sha256=mbz_sha256,
        created_at=created_at,
        finished_at=finished_at,
    )


def _reasons(result: object) -> tuple[str, ...]:
    """The sentences the worker wrote when a build failed; anything else in `result` is not shown."""
    found = result.get("messages") if isinstance(result, dict) else None
    if not isinstance(found, list):
        return ()
    return tuple(item for item in found if isinstance(item, str))


def _size(result: object) -> int | None:
    size = result.get("size_bytes") if isinstance(result, dict) else None
    return size if isinstance(size, int) and not isinstance(size, bool) else None


def _restore_message(restore_result: object) -> str | None:
    text = restore_result.get("message") if isinstance(restore_result, dict) else None
    return text[:MAX_RESTORE_MESSAGE] if isinstance(text, str) and text else None

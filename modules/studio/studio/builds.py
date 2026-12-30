"""The build queue and one build run (PRD FR-S-06, FR-S-09, OPS-10; Studio design section 12 item 12).

The rows of `studio.build` are the queue, so no broker is added. A worker claims the oldest job with
`FOR UPDATE SKIP LOCKED` (two workers never take the same row), holds it for a lease, and renews the
lease between the steps of a build. A job whose lease ran out belongs to a worker that stopped, so
another worker may take it; after `MAX_ATTEMPTS` takes it is failed instead, so that a package that
kills its worker is not tried for ever.

`generated` means the file was written. It does not mean the file restores: only the harness proves
that, and until it reports `restore_state` stays `pending` (module rule 1).

Every function takes an open psycopg connection in autocommit mode. Failures of a build are written to
the row as sentences for the mentor (PRD UI-05); the log names the build and its outcome, never the
package text, a path or an error's own text.
"""

from __future__ import annotations

import hashlib
import logging
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from media_storage.base import MediaStore, StorageError
from psycopg.types.json import Jsonb

from studio import messages
from studio.backup import BuildRefused, build_mbz
from studio.config import Settings
from studio.package_store import PackageStoreError, read_stored_zip
from studio.package_zip import ZipRefused, unpack_zip

MAX_ATTEMPTS = 3
# Where a running build is written. `studio build` writes through a view that holds only its own rows.
BUILDS = "studio.build"

log = logging.getLogger("studio.builds")

# The oldest job that is queued, or running with a lease that ran out. SKIP LOCKED passes over a row
# another worker is claiming at this moment, so two workers never wait for each other or take one job.
_CLAIM = """
WITH next AS (
    SELECT id FROM studio.build
     WHERE state = 'queued' OR (state = 'running' AND lease_expires_at < now())
     ORDER BY created_at, id
       FOR UPDATE SKIP LOCKED
     LIMIT 1
), taken AS (
    UPDATE studio.build b
       SET state = 'running',
           claimed_by = %s,
           attempts = b.attempts + 1,
           lease_expires_at = now() + make_interval(secs => %s),
           heartbeat_at = now()
      FROM next
     WHERE b.id = next.id
    RETURNING b.id, b.mode, b.attempts, b.package_version_id
)
SELECT t.id, t.mode, t.attempts, v.storage_path, v.content_hash
  FROM taken t
  JOIN studio.package_version v ON v.id = t.package_version_id
"""

_GIVE_UP = """
UPDATE studio.build
   SET state = 'failed', result = %s, finished_at = now(), lease_expires_at = NULL
 WHERE state = 'running' AND lease_expires_at < now() AND attempts >= %s
"""

_HEARTBEAT = """
UPDATE {table}
   SET lease_expires_at = now() + make_interval(secs => %s), heartbeat_at = now()
 WHERE id = %s AND claimed_by = %s AND state = 'running'
"""

_GENERATED = """
UPDATE {table}
   SET state = 'generated', mbz_path = %s, mbz_sha256 = %s, result = %s,
       finished_at = now(), lease_expires_at = NULL
 WHERE id = %s AND claimed_by = %s AND state = 'running'
"""

_FAILED = """
UPDATE {table}
   SET state = 'failed', result = %s, finished_at = now(), lease_expires_at = NULL
 WHERE id = %s AND claimed_by = %s AND state = 'running'
"""


@dataclass(frozen=True)
class Job:
    """A claimed build: what to build, and where the stored package version is."""

    id: UUID
    mode: str
    attempts: int
    storage_path: str
    content_hash: str
    table: str = BUILDS  # one of our own names, never input


def claim_next(
    connection: psycopg.Connection[Any], worker_id: str, *, lease_seconds: float
) -> Job | None:
    """Take the next job for `worker_id`, or None when there is none to take."""
    with connection.transaction():
        connection.execute(
            _GIVE_UP,
            (
                Jsonb(
                    {"messages": [messages.BUILD_GAVE_UP.format(attempts=MAX_ATTEMPTS)]}
                ),
                MAX_ATTEMPTS,
            ),
        )
        row = connection.execute(_CLAIM, (worker_id, lease_seconds)).fetchone()
    if row is None:
        return None
    return Job(
        id=row[0],
        mode=row[1],
        attempts=row[2],
        storage_path=row[3],
        content_hash=row[4],
    )


def heartbeat(
    connection: psycopg.Connection[Any],
    build_id: UUID,
    worker_id: str,
    *,
    lease_seconds: float,
    table: str = BUILDS,
) -> bool:
    """Renew the lease. False when `worker_id` no longer holds the build: stop working on it."""
    return (
        connection.execute(
            _HEARTBEAT.format(table=table), (lease_seconds, build_id, worker_id)
        ).rowcount
        == 1
    )


def finish_generated(
    connection: psycopg.Connection[Any],
    build_id: UUID,
    worker_id: str,
    *,
    mbz_path: str,
    mbz_sha256: str,
    size_bytes: int,
    table: str = BUILDS,
) -> bool:
    """Record the file. False (and no change) when `worker_id` no longer holds the build."""
    result = Jsonb({"size_bytes": size_bytes})
    done = connection.execute(
        _GENERATED.format(table=table),
        (mbz_path, mbz_sha256, result, build_id, worker_id),
    )
    return done.rowcount == 1


def finish_failed(
    connection: psycopg.Connection[Any],
    build_id: UUID,
    worker_id: str,
    reasons: list[str],
    *,
    table: str = BUILDS,
) -> bool:
    """Record why the build failed. False (and no change) when `worker_id` no longer holds it."""
    done = connection.execute(
        _FAILED.format(table=table), (Jsonb({"messages": reasons}), build_id, worker_id)
    )
    return done.rowcount == 1


def process_one(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    settings: Settings,
    *,
    worker_id: str,
    now: Callable[[], int] = lambda: int(time.time()),
) -> bool:
    """Take one job and run it. False when the queue had nothing; True when a job was handled,
    whether it was generated, failed, or lost to another worker on the way."""
    job = claim_next(connection, worker_id, lease_seconds=settings.worker_lease_seconds)
    if job is None:
        return False
    log.info("build_started", extra={"action": "build", "build_id": str(job.id)})
    # A database error here is not caught: the row keeps its lease, so another poll takes the job
    # again, and the caller logs the failure.
    outcome = run_job(connection, store, settings, job, worker_id, now)
    log.info(
        "build_finished",
        extra={"action": "build", "build_id": str(job.id), "outcome": outcome},
    )
    return True


def run_job(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    settings: Settings,
    job: Job,
    worker_id: str,
    now: Callable[[], int],
) -> str:
    if job.mode != "full":
        return _fail(connection, job, worker_id, [messages.BUILD_MODE_NOT_AVAILABLE])
    with tempfile.TemporaryDirectory() as temp:
        archive, folder = Path(temp) / "package.zip", Path(temp) / "package"
        try:
            read_stored_zip(store, job.storage_path, job.content_hash, archive)
            unpack_zip(archive, folder, limits=settings.limits())
            if not heartbeat(
                connection,
                job.id,
                worker_id,
                lease_seconds=settings.worker_lease_seconds,
                table=job.table,
            ):
                return "lost"
            data = build_mbz(
                folder,
                now=now(),
                timezone=settings.build_timezone,
                config=settings.validation_config(),
                practice_enabled=settings.practice_enabled,
            )
        except PackageStoreError as error:
            reason = (
                messages.STORE_CONTENT_CHANGED
                if error.message == messages.STORE_CONTENT_CHANGED
                else messages.BUILD_STORAGE_READ_FAILED
            )
            return _fail(connection, job, worker_id, [reason])
        except ZipRefused as refused:
            return _fail(connection, job, worker_id, [str(refused)])
        except BuildRefused as refused:
            return _fail(connection, job, worker_id, list(refused.reasons))
        return _store(connection, store, job, worker_id, data, Path(temp) / "build.mbz")


def _store(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    job: Job,
    worker_id: str,
    data: bytes,
    scratch: Path,
) -> str:
    """Write the file under a key that holds the build and the start of its hash, then record it."""
    digest = hashlib.sha256(data).hexdigest()
    key = f"builds/{job.id}/{digest[:16]}.mbz"
    scratch.write_bytes(data)
    try:
        store.put_file(key, scratch)
    except StorageError:
        return _fail(connection, job, worker_id, [messages.BUILD_STORAGE_WRITE_FAILED])
    try:
        recorded = finish_generated(
            connection,
            job.id,
            worker_id,
            mbz_path=key,
            mbz_sha256=digest,
            size_bytes=len(data),
            table=job.table,
        )
    except psycopg.Error:
        _forget(store, key)
        raise
    if not recorded:
        # Another worker holds the build now, and writes its own file: remove the one nothing refers to.
        _forget(store, key)
        return "lost"
    return "generated"


def _fail(
    connection: psycopg.Connection[Any], job: Job, worker_id: str, reasons: list[str]
) -> str:
    return (
        "failed"
        if finish_failed(connection, job.id, worker_id, reasons, table=job.table)
        else "lost"
    )


def _forget(store: MediaStore, key: str) -> None:
    """Delete a file that no row refers to; a failure to delete is not worth reporting."""
    try:
        store.delete(key)
    except StorageError:
        pass

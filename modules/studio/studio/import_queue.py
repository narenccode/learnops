"""The queue of backup imports and one import run (PRD FR-S-08, FR-S-10, OPS-10).

The rows of `studio.import_job` are the queue, claimed and leased like builds. The uploaded backup waits
in the package storage and is removed after the import ends, however it ends; a row says whether that was
done, so a worker that stops in between is made up for by the next poll of any worker. The package is made by
`studio.complete_import` in one transaction with the job's `done`, so a worker that stops in between
cannot leave a package behind a job that will be run again.

Every function takes an open psycopg connection in autocommit mode. The log names the job and the outcome,
never the backup's text, a path, a name or an error's own text.
"""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import yaml
from media_storage.base import MediaStore, NotFoundError, StorageError
from psycopg import errors as pg_errors
from psycopg.types.json import Jsonb

from studio import lease, messages
from studio.config import Settings
from studio.package_store import (
    Author,
    PackageStoreError,
    forget_stored,
    store_first_version,
    valid_slug,
)
from studio.package_zip import ZipRefused
from studio.reverse.archive import Limits as BackupLimits
from studio.reverse.archive import ReverseRefused
from studio.reverse.importer import ImportResult, import_mbz

MAX_ATTEMPTS = 3

log = logging.getLogger("studio.imports")

_INSERT = """
INSERT INTO studio.import_job
    (id, course_link_id, slug, upload_path, requested_by_iss, requested_by_sub, context_id)
VALUES (%s, %s, %s, %s, %s, %s, %s)
"""

_CLAIM = """
WITH next AS (
    SELECT id FROM studio.import_job
     WHERE state = 'queued' OR (state = 'running' AND lease_expires_at < now())
     ORDER BY created_at, id
       FOR UPDATE SKIP LOCKED
     LIMIT 1
)
UPDATE studio.import_job j
   SET state = 'running',
       claimed_by = %s,
       attempts = j.attempts + 1,
       lease_expires_at = now() + make_interval(secs => %s)
  FROM next
 WHERE j.id = next.id
RETURNING j.id, j.slug, j.upload_path
"""

_GIVE_UP = """
UPDATE studio.import_job
   SET state = 'failed', result = %s, finished_at = now(), lease_expires_at = NULL
 WHERE state = 'running' AND lease_expires_at < now() AND attempts >= %s
"""

_RENEW = """
UPDATE studio.import_job SET lease_expires_at = now() + make_interval(secs => %s)
 WHERE id = %s AND claimed_by = %s AND state = 'running'
"""

# The partial index import_job_upload_left serves this; a poll that finds nothing costs next to nothing.
_UPLOADS_LEFT = """
SELECT id, upload_path FROM studio.import_job
 WHERE state IN ('done', 'failed') AND NOT upload_removed
 ORDER BY finished_at
 LIMIT 20
"""

_UPLOAD_REMOVED = "UPDATE studio.import_job SET upload_removed = true WHERE id = %s"

_FAILED = """
UPDATE studio.import_job
   SET state = 'failed', result = %s, finished_at = now(), lease_expires_at = NULL
 WHERE id = %s AND claimed_by = %s AND state = 'running'
"""


@dataclass(frozen=True)
class Job:
    """A claimed import: the name asked for, and where the uploaded backup is."""

    id: UUID
    slug: str
    upload_path: str


@dataclass(frozen=True)
class ImportJob:
    """An import as a mentor may see it: never the upload's key or the worker that holds it."""

    id: UUID
    course_link_id: UUID
    state: str  # queued, running, done or failed
    messages: tuple[str, ...]  # why it failed
    package_id: UUID | None
    slug: str | None  # the made package's
    summary: dict[str, Any] | None  # ok, sections, activities and report, once done


def write_package(result: ImportResult, folder: Path, slug: str) -> str:
    """Write the imported files, with `slug` as the package's own when one was asked for; the slug."""
    files = dict(result.files)
    document = yaml.safe_load(files["course.yaml"])
    if slug:
        document["course"]["slug"] = slug
        files["course.yaml"] = yaml.safe_dump(
            document, allow_unicode=True, sort_keys=False, width=1000
        )
    for name, text in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")
    for name, data in result.binary_files.items():  # an .h5p is bytes, not text
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return str(document["course"]["slug"])


def request_import(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    course_link_id: UUID,
    slug: str,
    archive: Path,
    author: Author,
    *,
    context_id: str,
    before_commit: Callable[[psycopg.Connection[Any], UUID], None] | None = None,
) -> UUID:
    """Keep the uploaded `archive` and queue its import; the job's id.

    `before_commit(connection, job_id)` runs in the transaction after the insert; if it raises a
    `PackageStoreError`, nothing is queued."""
    job_id = uuid4()
    key = f"imports/{job_id}/upload.mbz"
    try:
        store.put_file(key, archive)
    except StorageError:
        raise PackageStoreError(
            "storage_failed", messages.STORE_STORAGE_FAILED
        ) from None
    values = (job_id, course_link_id, slug, key, author.iss, author.sub, context_id)
    written = False  # the insert ran; only COMMIT is left
    try:
        with connection.transaction():
            connection.execute(_INSERT, values)
            if before_commit is not None:
                before_commit(connection, job_id)
            written = True
    except PackageStoreError:
        forget_stored(store, key)  # the hook refused before the commit
        raise
    except psycopg.Error:
        if not written:
            forget_stored(store, key)  # rolled back: no row needs the file
        # An error while COMMIT itself ran may have committed (the reply was lost). Then the job
        # exists and needs its file, so the file stays, as for a package (`create_package`).
        raise PackageStoreError(
            "database_unavailable", messages.STORE_DATABASE_FAILED
        ) from None
    return job_id


_FIND = """
SELECT j.id, j.course_link_id, j.state, j.result, j.package_id, p.slug
  FROM studio.import_job j
  LEFT JOIN studio.package p ON p.id = j.package_id
 WHERE j.id = %s
"""


def find_import(connection: psycopg.Connection[Any], job_id: UUID) -> ImportJob | None:
    """The import with this id, or None. The caller checks that its course may be reached."""
    try:
        row = connection.execute(_FIND, (job_id,)).fetchone()
    except psycopg.Error:
        raise PackageStoreError(
            "database_unavailable", messages.STORE_DATABASE_FAILED
        ) from None
    if row is None:
        return None
    state, result = row[2], row[3]
    return ImportJob(
        id=row[0],
        course_link_id=row[1],
        state=state,
        messages=tuple(result["messages"]) if state == "failed" else (),
        package_id=row[4],
        slug=row[5],
        summary=result if state == "done" else None,
    )


def claim_next(
    connection: psycopg.Connection[Any], worker_id: str, *, lease_seconds: float
) -> Job | None:
    """Take the next import for `worker_id`, or None when there is none."""
    gave_up = {"messages": [messages.IMPORT_GAVE_UP.format(attempts=MAX_ATTEMPTS)]}
    with connection.transaction():
        connection.execute(_GIVE_UP, (Jsonb(gave_up), MAX_ATTEMPTS))
        row = connection.execute(_CLAIM, (worker_id, lease_seconds)).fetchone()
    return None if row is None else Job(row[0], row[1], row[2])


def remove_uploads(connection: psycopg.Connection[Any], store: MediaStore) -> None:
    """Remove the uploads of ended imports, and record it. One the storage cannot delete is left for a
    later poll; deleting a file that is already gone succeeds, so two workers may both do it."""
    for job_id, upload in connection.execute(_UPLOADS_LEFT).fetchall():
        try:
            store.delete(upload)
        except StorageError:
            log.warning(
                "import_upload_not_removed",
                extra={"action": "import", "import_id": str(job_id)},
            )
            continue
        connection.execute(_UPLOAD_REMOVED, (job_id,))


def process_one(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    settings: Settings,
    *,
    worker_id: str,
) -> bool:
    """Run one import. False when none was waiting. Uploads left by ended imports are removed either way.

    A database error, or a fault in the reader, is not caught: the row keeps its lease, another poll
    takes it again, and after `MAX_ATTEMPTS` it is failed."""
    job = claim_next(connection, worker_id, lease_seconds=settings.worker_lease_seconds)
    if job is not None:
        log.info("import_started", extra={"action": "import", "import_id": str(job.id)})
        outcome = run_job(connection, store, settings, job, worker_id)
        log.info(
            "import_finished",
            extra={"action": "import", "import_id": str(job.id), "outcome": outcome},
        )
    remove_uploads(connection, store)
    return job is not None


def run_job(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    settings: Settings,
    job: Job,
    worker_id: str,
) -> str:
    """Read the backup and make the package: `done`, `failed`, or `lost` to another worker."""
    limits = settings.limits()
    with tempfile.TemporaryDirectory(prefix="studio-import-") as temp:
        archive, folder = Path(temp) / "upload.mbz", Path(temp) / "package"
        try:
            with lease.kept(
                connection,
                _RENEW,
                job.id,
                worker_id,
                settings.worker_lease_seconds,
                log=log,
                action="import",
                id_name="import_id",
            ):
                store.get_file(job.upload_path, archive)
                result = import_mbz(
                    archive,
                    timezone=settings.build_timezone,
                    config=settings.validation_config(),
                    limits=BackupLimits(
                        max_unpacked_bytes=limits.max_unzipped_bytes,
                        max_entries=limits.max_entries,
                    ),
                )
                folder.mkdir()
                slug = write_package(result, folder, job.slug)
                if not valid_slug(slug):
                    return _fail(connection, job, worker_id, messages.STORE_SLUG_BAD)
                package_id, digest, key = store_first_version(store, folder, limits)
        except (NotFoundError, StorageError):
            return _fail(connection, job, worker_id, messages.IMPORT_STORAGE_FAILED)
        except ReverseRefused as refused:
            return _fail(connection, job, worker_id, str(refused))
        except ZipRefused as refused:
            return _fail(connection, job, worker_id, str(refused))
        except PackageStoreError as error:
            return _fail(connection, job, worker_id, error.message)
    summary = {
        "ok": result.ok,
        "sections": result.report.sections,
        "activities": result.report.activities,
        "report": [asdict(item) for item in result.report.items],
    }
    return _complete(
        connection, store, job, worker_id, package_id, slug, digest, key, summary
    )


def _complete(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    job: Job,
    worker_id: str,
    package_id: UUID,
    slug: str,
    digest: str,
    key: str,
    summary: dict[str, Any],
) -> str:
    try:
        row = connection.execute(
            "SELECT studio.complete_import(%s, %s, %s, %s, %s, %s, %s)",
            (job.id, worker_id, package_id, slug, digest, key, Jsonb(summary)),
        ).fetchone()
    except pg_errors.UniqueViolation:
        forget_stored(store, key)
        return _fail(connection, job, worker_id, messages.STORE_SLUG_TAKEN)
    except (pg_errors.CheckViolation, pg_errors.ProgramLimitExceeded):
        forget_stored(store, key)
        return _fail(connection, job, worker_id, messages.STORE_SLUG_BAD)
    if row is None or not row[0]:
        forget_stored(store, key)
        return "lost"
    return "done"


def _fail(
    connection: psycopg.Connection[Any], job: Job, worker_id: str, reason: str
) -> str:
    done = connection.execute(
        _FAILED, (Jsonb({"messages": [reason]}), job.id, worker_id)
    )
    return "failed" if done.rowcount == 1 else "lost"

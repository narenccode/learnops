"""The queue of package validations and one validation run (PRD FR-S-03, OPS-10; Studio design section 12
item 36).

The rows of `studio.package_version` are the queue: every new version starts `queued`. A worker claims the
oldest with `SKIP LOCKED` and holds it for a lease; a version whose lease ran out belongs to a worker that
stopped, so another may take it, and after `MAX_ATTEMPTS` takes it is failed.

`done` means the rules ran, not that the package is good: the result says `ok` and lists the B1 errors per
item (`libs/contracts`) and, when B1 passed, the findings of the checker's rules (`libs/course_rules`,
design section 12 item 10), with the rules that did not run. `failed` means it could not be validated.

Every function takes an open psycopg connection in autocommit mode. The log names the version and the
outcome, never the package text, a path or an error's own text.
"""

from __future__ import annotations

import logging
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from contracts import ValidationReport, validate_package
from contracts.source import DirectorySource
from course_rules import Result, State, build_package_model, run_rules
from media_storage.base import MediaStore
from psycopg.types.json import Jsonb

from studio import messages
from studio.config import Settings
from studio.package_store import PackageStoreError, _database, read_stored_zip
from studio.package_zip import ZipRefused, unpack_zip

MAX_ATTEMPTS = 3

log = logging.getLogger("studio.validations")

# FOR NO KEY UPDATE: a build of the same version can still be queued while it is being validated.
_CLAIM = """
WITH next AS (
    SELECT id FROM studio.package_version
     WHERE validation_state = 'queued'
        OR (validation_state = 'running' AND validation_lease_expires_at < now())
     ORDER BY created_at, id
       FOR NO KEY UPDATE SKIP LOCKED
     LIMIT 1
)
UPDATE studio.package_version v
   SET validation_state = 'running',
       validation_claimed_by = %s,
       validation_attempts = v.validation_attempts + 1,
       validation_lease_expires_at = now() + make_interval(secs => %s)
  FROM next
 WHERE v.id = next.id
RETURNING v.id, v.validation_attempts, v.storage_path, v.content_hash
"""

_GIVE_UP = """
UPDATE studio.package_version
   SET validation_state = 'failed', validation_result = %s, validation_lease_expires_at = NULL,
       validation_claimed_by = NULL
 WHERE validation_state = 'running' AND validation_lease_expires_at < now() AND validation_attempts >= %s
"""

_FINISH = """
UPDATE studio.package_version
   SET validation_state = %s, validation_result = %s, validation_lease_expires_at = NULL,
       validation_claimed_by = NULL
 WHERE id = %s AND validation_claimed_by = %s AND validation_state = 'running'
"""

_RENEW = """
UPDATE studio.package_version SET validation_lease_expires_at = now() + make_interval(secs => %s)
 WHERE id = %s AND validation_claimed_by = %s AND validation_state = 'running'
"""


@dataclass(frozen=True)
class Job:
    """A claimed validation: which version, and where its stored zip is."""

    id: UUID
    attempts: int
    storage_path: str
    content_hash: str


def claim_next(
    connection: psycopg.Connection[Any], worker_id: str, *, lease_seconds: float
) -> Job | None:
    """Take the next version to validate, or None when there is none."""
    gave_up = {"messages": [messages.VALIDATION_GAVE_UP.format(attempts=MAX_ATTEMPTS)]}
    with connection.transaction():
        connection.execute(_GIVE_UP, (Jsonb(gave_up), MAX_ATTEMPTS))
        row = connection.execute(_CLAIM, (worker_id, lease_seconds)).fetchone()
    if row is None:
        return None
    return Job(id=row[0], attempts=row[1], storage_path=row[2], content_hash=row[3])


def finish(
    connection: psycopg.Connection[Any],
    version_id: UUID,
    worker_id: str,
    state: str,
    result: dict[str, Any],
) -> bool:
    """Record the outcome. False (and no change) when `worker_id` no longer holds the version."""
    done = connection.execute(_FINISH, (state, Jsonb(result), version_id, worker_id))
    return done.rowcount == 1


def process_one(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    settings: Settings,
    *,
    worker_id: str,
) -> bool:
    """Validate one version. False when none was waiting.

    A database error, or a fault in the validator, is not caught: the row keeps its lease, another poll
    takes it again, and after `MAX_ATTEMPTS` it is failed."""
    job = claim_next(connection, worker_id, lease_seconds=settings.worker_lease_seconds)
    if job is None:
        return False
    with _lease_kept(connection, job, worker_id, settings.worker_lease_seconds):
        state, result = _run(store, settings, job)
    recorded = finish(connection, job.id, worker_id, state, result)
    log.info(
        "validation_finished",
        extra={
            "action": "validation",
            "version_id": str(job.id),
            "outcome": state if recorded else "lost",
        },
    )
    return True


@contextmanager
def _lease_kept(
    connection: psycopg.Connection[Any],
    job: Job,
    worker_id: str,
    lease_seconds: float,
) -> Iterator[None]:
    """Renew the lease while the block runs, so that a long validation is not taken by another worker.

    A thread does it, because one step (the validator, the rules) can outlast a lease; a psycopg
    connection may be shared between threads. A worker that stops takes the thread with it, so its
    lease still runs out."""
    done = threading.Event()
    interval = lease_seconds * 0.33

    def renew() -> None:
        while not done.wait(interval):
            try:
                held = connection.execute(
                    _RENEW, (lease_seconds, job.id, worker_id)
                ).rowcount
            except psycopg.Error:
                log.warning(
                    "validation_lease_not_renewed",
                    extra={"action": "validation", "version_id": str(job.id)},
                )
                return
            if held != 1:
                return  # another worker has it; finish() will record nothing

    keeper = threading.Thread(target=renew, daemon=True)
    keeper.start()
    try:
        yield
    finally:
        done.set()
        keeper.join()


def _run(store: MediaStore, settings: Settings, job: Job) -> tuple[str, dict[str, Any]]:
    with tempfile.TemporaryDirectory() as temp:
        archive, folder = Path(temp) / "package.zip", Path(temp) / "package"
        try:
            read_stored_zip(store, job.storage_path, job.content_hash, archive)
            unpack_zip(archive, folder, limits=settings.limits())
        except PackageStoreError as error:
            reason = (
                messages.STORE_CONTENT_CHANGED
                if error.message == messages.STORE_CONTENT_CHANGED
                else messages.VALIDATION_STORAGE_READ_FAILED
            )
            return "failed", {"messages": [reason]}
        except ZipRefused as refused:
            return "failed", {"messages": [str(refused)]}
        source = DirectorySource(folder)
        report = validate_package(source, config=settings.validation_config())
        checked: list[Result] = []
        if report.ok:  # the checker's model is built only from a package that passes B1
            built = build_package_model(
                source, settings.build_timezone, config=settings.validation_config()
            )
            checked = run_rules(
                built.model, protected_idnumbers=settings.protected_idnumbers
            )
    return "done", _result(report, checked)


def _result(report: ValidationReport, checked: list[Result]) -> dict[str, Any]:
    findings = [_rule(r) for r in checked if r.state is State.FINDING]
    return {
        "ok": report.ok and not findings,
        "errors": [asdict(issue) for issue in report.errors],
        "not_checked": [asdict(issue) for issue in report.not_checked],
        "rules_ran": report.ok,
        "findings": findings,
        "rules_not_checked": [
            _rule(r) for r in checked if r.state is State.NOT_CHECKED
        ],
    }


def _rule(result: Result) -> dict[str, Any]:
    item = result.item
    return {
        "rule": result.rule,
        "severity": result.severity,
        "section": None if item is None else item.section,
        "idnumber": None if item is None else item.idnumber,
        "message": result.message,
        "fix_hint": result.fix_hint,
        "reason_code": result.reason_code,
    }


def read_validation(
    connection: psycopg.Connection[Any], version_id: UUID
) -> tuple[str, dict[str, Any] | None]:
    """The state of a version's validation, and its result once there is one (FR-S-03)."""
    with _database():
        row = connection.execute(
            "SELECT validation_state, validation_result FROM studio.package_version WHERE id = %s",
            (version_id,),
        ).fetchone()
    if row is None:
        raise PackageStoreError("not_found", messages.PACKAGES_FAILED)
    return row[0], row[1]

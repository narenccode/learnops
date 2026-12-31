"""The practice queue: the worker takes a queued draft, asks the model and stores the answer
(FR-S-12, design 15.2, PRD OPS-10, B5).

The same shape as the import and build queues: a draft is claimed with a lease that a long step keeps
renewing, a worker that stops leaves it to be taken again, and after `MAX_ATTEMPTS` takes it is failed.
What is sent to the model is the text of one week (`week.py`) and the number of items asked for; what comes
back is checked against the draft's own kind (`checks.py`) and stored as a draft card for a mentor to review.
Nothing here reaches a learner or Moodle (root rule 5), and no model text is ever written into a log or a
message: a failure says what happened and what to do, in words of our own (UI-05).
"""

from __future__ import annotations

import logging
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import model_interface as model
import psycopg
from media_storage.base import MediaStore
from model_interface.call_log import is_test_run, reset_call_logger

from studio import lease, messages
from studio.config import Settings
from studio.package_store import PackageStoreError, read_stored_zip
from studio.practice import store, tasks, week
from studio.practice.tasks import PracticeError

MAX_ATTEMPTS = 3
PURGE_EVERY_SECONDS = 3600.0

log = logging.getLogger("studio.practice")

# Drafts that were dropped, or failed, are deleted after `STUDIO_PRACTICE_RETENTION_DAYS`; once an hour is
# often enough, and a poll that finds nothing to do costs next to nothing.
_next_purge = 0.0

_CLAIM = """
WITH next AS (
    SELECT id FROM studio.practice_draft
     WHERE state = 'queued' OR (state = 'drafting' AND lease_expires_at < now())
     ORDER BY created_at, id
       FOR UPDATE SKIP LOCKED
     LIMIT 1
)
UPDATE studio.practice_draft d
   SET state = 'drafting',
       claimed_by = %s,
       attempts = d.attempts + 1,
       lease_expires_at = now() + make_interval(secs => %s)
  FROM next
 WHERE d.id = next.id
RETURNING d.id, d.package_id, d.package_version_id, d.week_slug, d.kind, d.max_items, d.attempts
"""

_GIVE_UP = """
UPDATE studio.practice_draft
   SET state = 'failed', failure = %s, claimed_by = NULL, lease_expires_at = NULL
 WHERE state = 'drafting' AND lease_expires_at < now() AND attempts >= %s
"""

_RENEW = """
UPDATE studio.practice_draft SET lease_expires_at = now() + make_interval(secs => %s)
 WHERE id = %s AND claimed_by = %s AND state = 'drafting'
"""

_VERSION = """
SELECT storage_path, content_hash FROM studio.package_version WHERE id = %s AND package_id = %s
"""


@dataclass(frozen=True)
class Claimed:
    id: UUID
    package_id: UUID
    version_id: UUID
    week_slug: str
    kind: str
    max_items: int
    attempt: (
        int  # which take of the draft this is; with the worker's name it is the claim
    )


def claim_next(
    connection: psycopg.Connection[Any], worker_id: str, *, lease_seconds: float
) -> Claimed | None:
    """Take the next queued draft for `worker_id`, or None when there is none. Drafts whose worker
    stopped `MAX_ATTEMPTS` times are failed first, with a sentence."""
    gave_up = messages.PRACTICE_GAVE_UP.format(attempts=MAX_ATTEMPTS)
    with connection.transaction():
        connection.execute(_GIVE_UP, (gave_up, MAX_ATTEMPTS))
        row = connection.execute(_CLAIM, (worker_id, lease_seconds)).fetchone()
    return None if row is None else Claimed(*row)


def process_one(
    connection: psycopg.Connection[Any],
    media: MediaStore,
    settings: Settings,
    *,
    worker_id: str,
) -> bool:
    """Draft one set. False when none was waiting, or when practice is off (nothing is taken then).

    A database error, or a fault in the step, is not caught: the row keeps its lease, another poll takes
    it again, and after `MAX_ATTEMPTS` it is failed."""
    if not settings.practice_enabled:
        return False
    _purge_if_due(connection, settings.practice_retention_days)
    claimed = claim_next(
        connection, worker_id, lease_seconds=settings.worker_lease_seconds
    )
    if claimed is None:
        return False
    log.info(
        "practice_started", extra={"action": "practice", "draft_id": str(claimed.id)}
    )
    outcome = run_draft(connection, media, settings, claimed, worker_id)
    log.info(
        "practice_finished",
        extra={"action": "practice", "draft_id": str(claimed.id), "outcome": outcome},
    )
    return True


def run_draft(
    connection: psycopg.Connection[Any],
    media: MediaStore,
    settings: Settings,
    claimed: Claimed,
    worker_id: str,
) -> str:
    """Draft one claimed set: `ready`, `failed`, or `lost` when the worker's lease ran out and another worker
    took the draft (the claim is the worker's name and the take; a worker that lost it writes nothing)."""
    claim = (worker_id, claimed.attempt)
    try:
        with lease.kept(
            connection,
            _RENEW,
            claimed.id,
            worker_id,
            settings.worker_lease_seconds,
            log=log,
            action="practice",
            id_name="draft_id",
        ):
            title, text = _week_of(connection, media, settings, claimed)
            _lab_model_only()
            spec = tasks.task_spec(claimed.kind)
            inputs = {
                "week_title": title,
                "week_text": text,
                "max_items": claimed.max_items,
            }
            with _calls_logged(settings):
                result = model.run(
                    tasks.TASKS[claimed.kind], inputs, spec.output_schema
                )
            store.save_answer(
                connection,
                claimed.id,
                result.data,
                prompt_version=str(result.meta["prompt_version"]),
                provider=str(result.meta["provider"]),
                model=str(result.meta["model"]),
                claim=claim,
            )
        return "ready"
    except store.ClaimLost:
        return "lost"
    except week.WeekError as error:
        return _fail(connection, claimed, claim, str(error))
    except _LabModelOnly:
        return _fail(connection, claimed, claim, messages.PRACTICE_LAB_MODEL_ONLY)
    except _CallLogDown:
        return _fail(connection, claimed, claim, messages.PRACTICE_CALL_LOG_DOWN)
    except model.ModelError:
        return _fail(connection, claimed, claim, messages.PRACTICE_MODEL_FAILED)
    except PracticeError as error:
        # The checks say what was wrong with the answer in words of our own, with no model text in them.
        return _fail(
            connection,
            claimed,
            claim,
            messages.PRACTICE_ANSWER_REFUSED.format(reason=error),
        )


class _LabModelOnly(Exception):
    pass


class _CallLogDown(Exception):
    pass


def _lab_model_only() -> None:
    """Drafts are made by the lab model only: no hosted-model spending is added (design 15.7)."""
    if model.get_provider().name == "hosted":
        raise _LabModelOnly


@contextmanager
def _calls_logged(settings: Settings) -> Iterator[None]:
    """Log every model call to `shared.model_calls` on a connection of its own (PRD B5.3): outside a test
    run `model.run()` refuses to call a model without a call logger. The log is autocommit, so the record
    of a failed call stays when the step's own work is undone. It holds the provider, model, time, tokens
    and cost, never the prompt or the answer."""
    if is_test_run():
        yield
        return
    if not settings.database_url:
        raise _CallLogDown
    try:
        connection = psycopg.connect(
            settings.database_url,
            autocommit=True,
            connect_timeout=max(1, round(settings.database_timeout_seconds)),
        )
    except psycopg.Error:
        raise _CallLogDown from None  # the driver's text can hold the address and the password
    try:
        model.configure_call_logger(model.PostgresCallLogger(connection))
        yield
    finally:
        reset_call_logger()
        connection.close()


def _week_of(
    connection: psycopg.Connection[Any],
    media: MediaStore,
    settings: Settings,
    claimed: Claimed,
) -> tuple[str, str]:
    """The week's title and text, from the stored version the draft was asked for."""
    row = connection.execute(
        _VERSION, (claimed.version_id, claimed.package_id)
    ).fetchone()
    if row is None:
        raise week.WeekError(messages.PRACTICE_VERSION_UNREADABLE)
    with tempfile.TemporaryDirectory(prefix="studio-practice-") as temp:
        archive = Path(temp) / "version.zip"
        try:
            read_stored_zip(media, row[0], row[1], archive)
        except PackageStoreError:
            raise week.WeekError(messages.PRACTICE_VERSION_UNREADABLE) from None
        return week.week_of(archive, claimed.week_slug, limits=settings.limits())


def _fail(
    connection: psycopg.Connection[Any],
    claimed: Claimed,
    claim: store.Claim,
    reason: str,
) -> str:
    """Fail the draft, but only while this worker still holds it: a draft another worker took is left alone."""
    try:
        store.fail_draft(connection, claimed.id, reason, claim=claim)
    except store.ClaimLost:
        return "lost"
    return "failed"


def _purge_if_due(connection: psycopg.Connection[Any], days: int) -> None:
    global _next_purge
    now = time.monotonic()
    if now < _next_purge:
        return
    _next_purge = now + PURGE_EVERY_SECONDS
    removed = store.purge_expired(connection, days)
    if removed:
        log.info("practice_purged", extra={"action": "practice", "count": removed})

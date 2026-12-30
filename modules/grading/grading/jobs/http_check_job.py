"""The `http_check` job (FR-G-02; design §5.3, §9.3; §13 row 16): test a submission's demo link.

The fetch queues one for each new version whose marking table has an `http_ok` check (#427's
`check_run`). The job's payload holds the check run, the demo link and the table's `http_ok`
checks (`<criterion>.<check>` keys). This handler runs the merged `check_http_ok` (one request
budget of 10 s, at most 3 redirects, public addresses only, no body read) and stores one
`submission_check` row per check:
* pass, fail or error with `check_http_ok`'s reason code;
* evidence written by the tool ("HTTP 200 in 412 ms"), so `learner_originated` is false; the page's
  content is never read, and the link itself is not stored in a table.

A demo that does not work is a `fail`, a result, not a reason to try again. Only a database that
drops asks for a retry. A row already stored for a check (the job ran twice) is left as it is.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from ..http_ok import HttpOkResult, check_http_ok
from ..check_jobs import has_check_job
from .draft_job import queue_draft
from .queue import QueueSettings, still_held
from .runner import Failed, Handler, JobContext, Retry

# Proposed: the check's own budget is 10 s (PRD C3.5); this leaves room for the database.
HTTP_CHECK_MAX_RUN_S: Final = 60.0
CHECK_KEY_CHARS: Final = frozenset("0123456789.")
INSERT_CHECK: Final = (
    "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, "
    "result, reason_code, evidence, learner_originated, duration_ms) "
    "VALUES (%s, %s, 'http_ok', %s, %s, %s, %s, false, %s) "
    "ON CONFLICT (check_run_id, check_key) DO NOTHING"
)

Check = Callable[[object], HttpOkResult]


def evidence(result: HttpOkResult) -> str:
    """Short evidence written by the tool: the status and time, or the reason and time."""
    if result.status is not None:
        return f"HTTP {result.status} in {result.duration_ms} ms"
    return f"No HTTP answer ({result.reason_code}) after {result.duration_ms} ms"


def _payload(
    payload: Mapping[str, Any],
) -> tuple[uuid.UUID, str, list[tuple[str, Any]]]:
    """The check run, the link and the checks, or `Failed`: a payload the fetch did not write is
    refused, never guessed at."""
    try:
        run = uuid.UUID(str(payload["check_run"]))
        url = payload["demo_url"]
        checks = [(c["key"], c.get("arg")) for c in payload["checks"]]
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Failed("bad_payload") from None
    if (
        not isinstance(url, str)
        or not checks
        or not all(
            isinstance(key, str) and key and set(key) <= CHECK_KEY_CHARS
            for key, _ in checks
        )
        or not all(arg is None or isinstance(arg, str) for _, arg in checks)
    ):
        raise Failed("bad_payload")
    return run, url, checks


def http_check_handler(
    connect: Callable[[], Any],
    check: Check = check_http_ok,
    settings: QueueSettings | None = None,
) -> Handler:
    """The runner's handler for `http_check` jobs: its own database connection per job. Storing
    the result queues the version's draft in the same transaction (design §5.3)."""

    def handle(context: JobContext) -> None:
        run, url, checks = _payload(context.job.payload)
        result = check(url)  # never raises: every input gives pass, fail or error
        if context.lease_lost.is_set():
            return  # another worker may hold the job now
        try:
            database = connect()
        except Exception as error:
            if _database_dropped(error):
                raise Retry("database_unavailable") from None
            raise
        try:
            with database.transaction():
                # The local event can lag database lease expiry. Lock and fence the claim
                # before storing results or queuing downstream work.
                if not still_held(database, context.job, lock=True):
                    return
                for key, argument in checks:
                    database.execute(
                        INSERT_CHECK,
                        (
                            run,
                            key,
                            argument,
                            result.result,
                            result.reason_code,
                            evidence(result),
                            result.duration_ms,
                        ),
                    )
                job = context.job
                # With sandbox checks in the same run, the draft waits for those too.
                if job.version_id is not None and not has_check_job(database, run):
                    queue_draft(
                        database,
                        settings or QueueSettings(),
                        job.run_id,
                        job.site_id,
                        job.moodle_course_id,
                        job.version_id,
                        run,
                    )
        except Exception as error:
            if _database_dropped(error):
                raise Retry("database_unavailable") from None
            raise
        finally:
            close = getattr(database, "close", None)
            if close is not None:
                close()

    return handle


def _database_dropped(error: Exception) -> bool:
    try:
        import psycopg
    except ImportError:  # no driver: it cannot be the database
        return False
    return isinstance(error, psycopg.OperationalError)

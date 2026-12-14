"""The check worker (FR-C-09; checker design §5.1, PRD OPS-10).

A check never runs inside a web request: the web service queues a run in `checker.run`, and this
process claims it, checks the uploaded file, stores the report and deletes the upload.

`python -m checker.worker` runs until it is stopped; `--once` empties the queue and exits.
`--dry-run` reads nothing and changes nothing; `--check` tests the settings and the database.
The worker has no undo of its own: a stored run is removed with `checker runs delete <run-id>`.

Logs are one JSON object per line. They never hold the database address, a file name or content.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, NoReturn

import psycopg
from audit_log import AuditEntry, AuditError, record

from . import messages, runs
from .check import check_backup
from .errors import UsageError
from .report import to_json

DATABASE_VARIABLE = "CHECKER_DATABASE_URL"
UPLOAD_DIR_VARIABLE = "CHECKER_UPLOAD_DIR"
POLL_SECONDS = 2.0


class _Parser(argparse.ArgumentParser):
    """argparse repeats what was typed, which can be a pasted secret (C-06)."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(2, messages.WORKER_ARGUMENTS + "\n")


def process_next(connection: psycopg.Connection[Any], upload_dir: Path) -> bool:
    """Claim and finish one queued run. False when the queue is empty."""
    run = runs.claim_next(connection)
    if run is None:
        return False
    upload = _upload_path(upload_dir, run.source.upload)
    try:
        status, results = _check(run, upload)
        try:
            _end(connection, run, status, results)
        except (ValueError, psycopg.DataError) as error:
            # A report the database cannot hold (a NUL character, say) must not leave the run
            # `running` or stop the worker.
            _log("run_error", run_id=str(run.id), error=type(error).__name__)
            status = "failed"
            _end(connection, run, status, {"error": messages.WORKER_UNEXPECTED})
        _log("run_ended", run_id=str(run.id), status=status)
    finally:
        # The upload is kept only until it is checked (design §5.1), also when the check failed.
        if upload is not None:
            upload.unlink(missing_ok=True)
    return True


def _end(
    connection: psycopg.Connection[Any],
    run: runs.Run,
    status: Literal["succeeded", "failed"],
    results: dict[str, Any],
) -> None:
    """The result and its audit entry are saved together or not at all (OPS-06)."""
    entry = AuditEntry(
        module="checker",
        actor="system:checker-worker",
        action="run.end",
        iss=run.owner.iss if run.owner else None,
        lti_context_id=run.owner.context_id if run.owner else None,
        object_ids={"run_id": str(run.id)},
    )
    with connection.transaction():
        runs.end(connection, run.id, status, results)
        record(connection, entry)


def _check(
    run: runs.Run, upload: Path | None
) -> tuple[Literal["succeeded", "failed"], dict[str, Any]]:
    if run.source.kind != "mbz":
        # A zip of a package folder needs the shared zip reader, which is not on `main` yet.
        return "failed", {"error": messages.WORKER_NO_PACKAGES}
    if upload is None or upload.is_symlink() or not upload.is_file():
        return "failed", {"error": messages.WORKER_NO_UPLOAD}
    try:
        report = check_backup(upload, run.run_date, name=Path(run.source.name).stem)
    except (
        UsageError
    ) as error:  # an unreadable backup or a bad limit: it says what to do
        return "failed", {"error": str(error)}
    except Exception as error:  # one broken upload must not stop the worker
        _log("run_error", run_id=str(run.id), error=type(error).__name__)
        return "failed", {"error": messages.WORKER_UNEXPECTED}
    return "succeeded", to_json(report)


def _upload_path(upload_dir: Path, upload: str | None) -> Path | None:
    """The waiting file. `runs.Source` already refuses a name that leaves the folder."""
    return None if upload is None else upload_dir / upload


def serve(
    connection: psycopg.Connection[Any],
    upload_dir: Path,
    *,
    once: bool,
    stop: threading.Event,
    poll_seconds: float = POLL_SECONDS,
) -> int:
    """Work through the queue. A stop request ends after the run in hand. Returns runs done."""
    done = 0
    while not stop.is_set():
        if process_next(connection, upload_dir):
            done += 1
        elif once:
            break
        else:
            stop.wait(poll_seconds)
    return done


def main(argv: Sequence[str] | None = None) -> int:
    parser = _Parser(
        prog="checker.worker", description=messages.WORKER_HELP, allow_abbrev=False
    )
    parser.add_argument("--once", action="store_true", help=messages.WORKER_HELP_ONCE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help=messages.HELP_DRY_RUN)
    mode.add_argument("--check", action="store_true", help=messages.HELP_CHECK)
    options = parser.parse_args(argv)
    if options.dry_run:
        print(messages.WORKER_DRY_RUN)
        return 0
    try:
        url, upload_dir = _settings()
        with psycopg.connect(url, autocommit=True) as connection:
            if options.check:
                connection.execute("SELECT 1 FROM checker.run LIMIT 1")
                print(messages.WORKER_CHECK_OK)
                return 0
            stop = threading.Event()
            for number in (signal.SIGINT, signal.SIGTERM):
                signal.signal(number, lambda *_: stop.set())
            done = serve(connection, upload_dir, once=options.once, stop=stop)
            _log("worker_stopped", runs=done)
            return 0
    except UsageError as error:
        print(str(error), file=sys.stderr)
    except (psycopg.Error, AuditError) as error:
        # The message of a database error can hold the address: print the class name only.
        print(
            messages.WORKER_DATABASE.format(
                name=DATABASE_VARIABLE, error=type(error).__name__
            ),
            file=sys.stderr,
        )
    return 2


def _settings() -> tuple[str, Path]:
    url = os.environ.get(DATABASE_VARIABLE, "")
    folder = os.environ.get(UPLOAD_DIR_VARIABLE, "")
    for name, value in ((DATABASE_VARIABLE, url), (UPLOAD_DIR_VARIABLE, folder)):
        if not value:
            raise UsageError(messages.WORKER_NO_VARIABLE.format(name=name))
    if not Path(folder).is_dir():
        raise UsageError(messages.WORKER_NO_FOLDER.format(name=UPLOAD_DIR_VARIABLE))
    return url, Path(folder)


def _log(event: str, **fields: object) -> None:
    print(json.dumps({"event": event, **fields}), flush=True)


if __name__ == "__main__":
    sys.exit(main())

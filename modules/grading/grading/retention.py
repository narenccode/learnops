"""`python -m grading.retention`: delete what grading keeps only for `GRADING_RETENTION_DAYS`.

    python -m grading.retention              # delete what is due, then say how many rows went
    python -m grading.retention --dry-run    # how many rows are due; deletes nothing
    python -m grading.retention --check      # the settings and the database answer

PRD C3.5 "What is kept" (Q34, decided by the guide): report excerpts, and check results with their
evidence, are deleted after `GRADING_RETENTION_DAYS` (30 by default); so are similarity
fingerprints and flags (`docs/data-map.md`). After the same period the
payload of a job that has ended (the learner's demo link or repository URL) is emptied (Q72,
decided by the guide); the job row stays, so what refers to it stays valid, and a queued or running
job is never touched. Drafts, approvals and write attempts keep the project retention and are never
touched here. Run it on a schedule (once a day is enough). Each batch is changed together with its
`shared.audit_log` entry (`system:grading-retention`, the table, the count and the cutoff: never
text).

Exit codes (PRD OPS-05): 0 OK, 2 error. `--config <file>` gives the same options as a YAML file.
**Undo:** none. A deleted row comes back only from a database backup (OPS-08); look first with
--dry-run.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, NoReturn, TextIO

from audit_log import AuditEntry, record

from . import messages
from .config import ConfigValue, load_config
from .errors import UsageError
from .excerpts import load_excerpt_settings
from .jobs.queue import SettingsError
from .worker import connect_database

EXIT_OK, EXIT_ERROR = 0, 2
ACTOR: Final = "system:grading-retention"
OPTIONS: Final[Mapping[str, type]] = {"dry-run": bool, "check": bool}
# Rows per transaction: short locks, and a batch and its audit entry commit together.
BATCH: Final = 1000

Connect = Callable[[str], Any]


@dataclass(frozen=True)
class Kept:
    """One kind of row under the setting: its table and what makes a row due at `cutoff`."""

    table: str
    due: str  # a condition on the row, with one %(cutoff)s or %(now)s placeholder


# Excerpts carry their own expiry, set when stored; check results only their creation time.
KINDS: Final = (
    Kept("submission_excerpt", "expires_at <= %(now)s"),
    Kept("submission_check", "created_at < %(cutoff)s"),
    Kept("similarity_fingerprint", "created_at < %(cutoff)s"),
    Kept("similarity_flag", "created_at < %(cutoff)s"),
)

# Q72: a job that ended before the cutoff loses its payload and the mentor's pseudonymous id
# (`requested_by`; the guide keeps only non-identifying audit information); the row and its other
# audit columns stay. Only ended statuses: a queued or running job still needs its payload, and the
# claim query never picks an ended job back up. The last condition keeps a cleared job from being
# counted twice.
JOB_PAYLOAD: Final = Kept(
    "job",
    "status IN ('done', 'failed', 'cancelled') AND finished_at < %(cutoff)s "
    "AND (payload <> '{}'::jsonb OR requested_by IS NOT NULL)",
)


@dataclass(frozen=True)
class Cutoff:
    now: datetime
    cutoff: datetime  # now minus GRADING_RETENTION_DAYS


def _when(moment: datetime) -> str:
    """UTC, to the second, with "Z": the audit log's ids take no "+"."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def cutoff(database: Any, days: int) -> Cutoff:
    """One moment for the whole run, read from the database clock."""
    now, before = database.execute(
        "SELECT now(), now() - make_interval(days => %s)", (days,)
    ).fetchone()
    return Cutoff(now, before)


def due(database: Any, at: Cutoff) -> dict[str, int]:
    """How many rows of each kind are due; nothing is deleted."""
    params = {"now": at.now, "cutoff": at.cutoff}
    return {
        kind.table: int(
            database.execute(
                f"SELECT count(*) FROM grading.{kind.table} WHERE {kind.due}",  # noqa: S608 - fixed names
                params,
            ).fetchone()[0]
        )
        for kind in (*KINDS, JOB_PAYLOAD)
    }


def _audit(database: Any, action: str, table: str, count: int, at: Cutoff) -> None:
    record(
        database,
        AuditEntry(
            module="grading",
            actor=ACTOR,
            action=action,
            object_ids={
                "table": f"grading.{table}",
                "count": count,
                "cutoff": _when(at.cutoff),
            },
        ),
    )


def delete_due(database: Any, at: Cutoff, batch: int = BATCH) -> dict[str, int]:
    """Delete what is due, `batch` rows per transaction, each with its audit entry."""
    params = {"now": at.now, "cutoff": at.cutoff, "batch": batch}
    deleted: dict[str, int] = {}
    for kind in KINDS:
        total = 0
        while True:
            with database.transaction():
                # No FOR UPDATE in the subquery: a row lock needs an UPDATE grant, which the
                # application role does not have on these tables (grading_app_role.sql). Nothing
                # else locks them, and the DELETE takes its own row locks.
                count = len(
                    database.execute(
                        f"DELETE FROM grading.{kind.table} WHERE id IN (SELECT id FROM "  # noqa: S608 - fixed names
                        f"grading.{kind.table} WHERE {kind.due} LIMIT %(batch)s) RETURNING id",
                        params,
                    ).fetchall()
                )
                if count:
                    _audit(database, "retention.deleted", kind.table, count, at)
            total += count
            if count < batch:
                break
        deleted[kind.table] = total
    deleted[JOB_PAYLOAD.table] = clear_job_payloads(database, at, batch)
    return deleted


def clear_job_payloads(database: Any, at: Cutoff, batch: int = BATCH) -> int:
    """Empty the payload and clear `requested_by` of jobs that ended before the cutoff (Q72).

    SKIP LOCKED leaves a row a worker holds for the next run, and the status is checked again in
    the UPDATE itself, so a job that is requeued between the two statements is not touched.
    """
    params = {"now": at.now, "cutoff": at.cutoff, "batch": batch}
    total = 0
    while True:
        with database.transaction():
            count = len(
                database.execute(
                    "UPDATE grading.job SET payload = '{}'::jsonb, requested_by = NULL WHERE id IN (SELECT id FROM "  # noqa: S608 - fixed names
                    f"grading.job WHERE {JOB_PAYLOAD.due} LIMIT %(batch)s FOR UPDATE SKIP LOCKED) "
                    f"AND {JOB_PAYLOAD.due} RETURNING id",
                    params,
                ).fetchall()
            )
            if count:
                _audit(
                    database, "retention.payload_cleared", JOB_PAYLOAD.table, count, at
                )
        total += count
        if count < batch:
            return total


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise UsageError(messages.RETENTION_BAD_USAGE)


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    connect: Connect = connect_database,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    env = os.environ if environ is None else environ
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err
    try:
        parser = _Parser(
            prog="python -m grading.retention", description=messages.RETENTION_HELP
        )
        parser.add_argument("--dry-run", dest="dry-run", action="store_true")
        parser.add_argument("--check", action="store_true")
        parser.add_argument("--config", type=Path)
        arguments = parser.parse_args(argv)
        settings: dict[str, ConfigValue] = {}
        if arguments.config is not None:
            settings = load_config(arguments.config, OPTIONS)
        for name in OPTIONS:
            if vars(arguments)[name]:
                settings[name] = True
        if settings.get("dry-run") and settings.get("check"):
            raise UsageError(messages.ERR_BOTH_MODES)
        url = env.get("GRADING_DATABASE_URL", "").strip()
        if not url.startswith(("postgresql://", "postgres://")):
            raise UsageError(messages.RETENTION_NO_DATABASE)
        days = load_excerpt_settings(env).retention_days
    except (UsageError, SettingsError) as error:
        print(error, file=stderr)
        return EXIT_ERROR
    try:
        database = connect(url)
    except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
        print(
            messages.WORKER_DATABASE_DOWN.format(kind=type(error).__name__), file=stderr
        )
        return EXIT_ERROR
    with database:
        at = cutoff(database, days)
        if settings.get("check"):
            print(messages.RETENTION_CHECK_OK.format(days=days), file=stdout)
            return EXIT_OK
        if settings.get("dry-run"):
            counts = due(database, at)
            template = messages.RETENTION_DRY_RUN
        else:
            counts = delete_due(database, at)
            template = messages.RETENTION_DONE
    print(
        template.format(
            excerpts=counts["submission_excerpt"],
            checks=counts["submission_check"],
            fingerprints=counts["similarity_fingerprint"],
            flags=counts["similarity_flag"],
            jobs=counts["job"],
            days=days,
            cutoff=_when(at.cutoff),
        ),
        file=stdout,
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())

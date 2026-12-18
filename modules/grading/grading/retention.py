"""`python -m grading.retention`: delete what grading keeps only for `GRADING_RETENTION_DAYS`.

    python -m grading.retention              # delete what is due, then say how many rows went
    python -m grading.retention --dry-run    # how many rows are due; deletes nothing
    python -m grading.retention --check      # the settings and the database answer

PRD C3.5 "What is kept" (Q34, decided by the guide): report excerpts, and check results with their
evidence, are deleted after `GRADING_RETENTION_DAYS` (30 by default). Drafts, approvals, write
attempts and jobs keep the project retention and are never touched here. Run it on a schedule
(once a day is enough). Each batch is deleted together with its `shared.audit_log` entry
(`system:grading-retention`, the table, the count and the cutoff: never text).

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
        for kind in KINDS
    }


def delete_due(database: Any, at: Cutoff, batch: int = BATCH) -> dict[str, int]:
    """Delete what is due, `batch` rows per transaction, each with its audit entry."""
    params = {"now": at.now, "cutoff": at.cutoff, "batch": batch}
    deleted: dict[str, int] = {}
    for kind in KINDS:
        total = 0
        while True:
            with database.transaction():
                count = len(
                    database.execute(
                        f"DELETE FROM grading.{kind.table} WHERE id IN (SELECT id FROM "  # noqa: S608 - fixed names
                        f"grading.{kind.table} WHERE {kind.due} LIMIT %(batch)s "
                        "FOR UPDATE SKIP LOCKED) RETURNING id",
                        params,
                    ).fetchall()
                )
                if count:
                    record(
                        database,
                        AuditEntry(
                            module="grading",
                            actor=ACTOR,
                            action="retention.deleted",
                            object_ids={
                                "table": f"grading.{kind.table}",
                                "count": count,
                                "cutoff": _when(at.cutoff),
                            },
                        ),
                    )
            total += count
            if count < batch:
                break
        deleted[kind.table] = total
    return deleted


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
            days=days,
            cutoff=_when(at.cutoff),
        ),
        file=stdout,
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())

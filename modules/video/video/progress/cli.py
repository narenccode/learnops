"""`python -m video.progress remove (--lesson FOLDER | --sub SUB --iss ISSUER) [--check] [--dry-run]`.

Deletes the watch progress and cue answers of one lesson (`courses/<course>/<module>/<lesson>`) or of
one person (their LTI `sub` with the platform's issuer, since a `sub` is only unique there). It asks for a typed yes. The deletion cannot be undone except from a
database backup. Exit codes: 0 done or nothing to do, 2 error.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from audit_log import AuditEntry, record

from video.progress import messages
from video.retention import cli
from video.retention import messages as retention_messages

ACTOR = "cli:video.progress"
TABLES = ("watch", "cue_response")


@dataclass(frozen=True)
class Found:
    watched: int
    answers: int


class Repository(Protocol):
    def find(self, folder: str | None, sub: str | None, iss: str | None) -> Found: ...
    def remove(self, folder: str | None, sub: str | None, iss: str | None) -> Found: ...
    def close(self) -> None: ...


def _where(
    folder: str | None, sub: str | None, iss: str | None
) -> tuple[str, tuple[str, ...]]:
    if sub is not None:
        assert iss is not None
        return "t.iss = %s AND t.sub = %s", (iss, sub)
    assert folder is not None
    _, course, lesson_id = cli._folder(folder)
    return "l.course_slug = %s AND l.lesson_id = %s", (course, lesson_id)


class PostgresRepository:
    def __init__(self, connection: Any) -> None:
        self._db = connection

    def _rows(
        self, table: str, folder: str | None, sub: str | None, iss: str | None
    ) -> list[Any]:
        where, params = _where(folder, sub, iss)
        return list(
            self._db.execute(
                f"SELECT l.id, l.iss, l.lti_context_id, count(*) FROM video.{table} t "  # noqa: S608
                f"JOIN video.lesson l ON l.id = t.lesson WHERE {where} "
                "GROUP BY l.id, l.iss, l.lti_context_id",
                params,
            ).fetchall()
        )

    def find(self, folder: str | None, sub: str | None, iss: str | None) -> Found:
        watched, answers = (
            sum(row[3] for row in self._rows(table, folder, sub, iss))
            for table in TABLES
        )
        return Found(watched, answers)

    def remove(self, folder: str | None, sub: str | None, iss: str | None) -> Found:
        where, params = _where(folder, sub, iss)
        with self._db.transaction():
            lessons: dict[Any, tuple[str, str]] = {}
            counts = []
            for table in TABLES:
                rows = self._rows(table, folder, sub, iss)
                lessons.update({row[0]: (row[1], row[2]) for row in rows})
                done = self._db.execute(
                    f"DELETE FROM video.{table} t USING video.lesson l "  # noqa: S608
                    f"WHERE l.id = t.lesson AND {where}",
                    params,
                )
                counts.append(done.rowcount)
            # One audit entry per lesson, with no identifier of a person (OPS-06).
            for lesson, (iss, context_id) in lessons.items():
                record(
                    self._db,
                    AuditEntry(
                        module="video",
                        actor=ACTOR,
                        action="progress.remove",
                        iss=iss,
                        lti_context_id=context_id,
                        object_ids={"lesson": str(lesson)},
                    ),
                )
        return Found(*counts)

    def close(self) -> None:
        self._db.close()


def _connect(url: str) -> Repository:
    import psycopg  # only a real run needs the driver

    return PostgresRepository(psycopg.connect(url, autocommit=True, connect_timeout=10))


def _parser() -> cli._Parser:
    parser = cli._Parser(prog="python -m video.progress", description=__doc__)
    parser.add_argument("command", choices=["remove"])
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--lesson", help="courses/<course>/<module>/<lesson>")
    target.add_argument("--sub", help="the person's LTI sub")
    parser.add_argument("--iss", help="the issuer of that sub (with --sub)")
    parser.add_argument("--check", action="store_true", help="count, change nothing")
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    connect: Callable[[str], Repository] = _connect,
    ask: Callable[[str], str] = cli._ask,
) -> int:
    values = os.environ if env is None else env

    def run() -> int:
        options = _parser().parse_args(argv)
        # Both refused before connecting: a sub without its issuer, and a bad lesson name.
        if (options.sub is None) != (options.iss is None) or "" in (
            options.sub,
            options.iss,
        ):
            raise cli._Refused(messages.ISSUER_NEEDED)
        if options.lesson is not None:
            cli._folder(options.lesson)
        url = values.get("VIDEO_DATABASE_URL", "").strip()
        if not url:
            raise cli._Refused(retention_messages.NO_DATABASE)
        repo = connect(url)
        try:
            found = repo.find(options.lesson, options.sub, options.iss)
            counts = {"watched": found.watched, "answers": found.answers}
            if found.watched == 0 and found.answers == 0:
                print(messages.NOTHING)
            elif options.check or options.dry_run:
                print(messages.FOUND.format(**counts))
            elif ask(messages.CONFIRM.format(**counts)).strip() != "yes":
                raise cli._Refused(messages.NOT_CONFIRMED)
            else:
                done = repo.remove(options.lesson, options.sub, options.iss)
                print(messages.DONE.format(watched=done.watched, answers=done.answers))
            return 0
        finally:
            repo.close()

    return cli.guarded(run)

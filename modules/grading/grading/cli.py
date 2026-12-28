"""The `grading` command line (PRD OPS-05, C-05; design §6.2; decision 0020).

    python -m grading fetch --site moodle53 --course-shortname <name> --dry-run | --check
    python -m grading write --site moodle53 --course-shortname <name> --approved-only [--dry-run | --check]

`write` is in `write_cli.py` (its own docstring says what it does).

--dry-run reads Moodle, report files included (in memory, never saved), and lists what a fetch
would take; --check tests that Moodle answers and downloads nothing (exit 0 OK, 1 course not found). A normal run is refused with exit 2 before Moodle is contacted, because
fetched submissions cannot be stored until the grading database exists: an unbuilt step never looks
like a finished one. Nothing is stored or sent, so there is nothing to undo.

The output holds counts, ids, statuses and reason codes only: never submission text, links, names
or the token. Moodle's names are printed with control characters replaced, and with any character
the output cannot encode (a Windows console page when the output is redirected) replaced too.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn, TextIO

from moodle_ws import (
    HttpTransport,
    MoodleClient,
    MoodleError,
    MoodleTransport,
    Site,
    find_course,
    get_assignments,
    get_submissions,
    load_site,
)

from . import messages
from .config import ConfigValue, load_config
from .errors import UsageError
from .jobs.fetch_job import queue_course_fetch
from .jobs.queue import SettingsError, load_queue_settings
from . import write_cli
from .fetch import AssignmentPlan, FetchPlan, file_reader, plan_fetch

EXIT_OK = 0
EXIT_PROBLEMS = 1
EXIT_ERROR = 2
# Who asked for a queued fetch, in `grading.job.requested_by`: the command, not a person.
REQUESTED_BY = "cli:grading-fetch"
OPTIONS: Mapping[str, type] = {
    "site": str,
    "course-shortname": str,
    "dry-run": bool,
    "check": bool,
}
# The keys each command takes, on the command line or in its --config file.
COMMAND_OPTIONS: Mapping[str, Mapping[str, type]] = {
    "fetch": OPTIONS,
    "write": {**OPTIONS, "approved-only": bool},
}


class _Parser(argparse.ArgumentParser):
    """argparse that raises instead of printing to the real stderr and exiting."""

    def error(self, message: str) -> NoReturn:
        raise UsageError(messages.ERR_USAGE.format(detail=message.capitalize() + "."))


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="grading", description=messages.PROGRAM_HELP, allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser(
        "fetch",
        help=messages.FETCH_HELP,
        description=messages.FETCH_HELP,
        allow_abbrev=False,
    )
    fetch.add_argument("--site", help=messages.HELP_SITE)
    fetch.add_argument(
        "--course-shortname", dest="course-shortname", help=messages.HELP_SHORTNAME
    )
    fetch.add_argument(
        "--dry-run", dest="dry-run", action="store_true", help=messages.HELP_DRY_RUN
    )
    fetch.add_argument("--check", action="store_true", help=messages.HELP_CHECK)
    fetch.add_argument("--config", type=Path, help=messages.HELP_CONFIG)
    write = commands.add_parser(
        "write",
        help=messages.WRITE_HELP,
        description=messages.WRITE_HELP,
        allow_abbrev=False,
    )
    write.add_argument("--site", help=messages.HELP_SITE)
    write.add_argument(
        "--course-shortname", dest="course-shortname", help=messages.HELP_SHORTNAME
    )
    write.add_argument(
        "--approved-only",
        dest="approved-only",
        action="store_true",
        help=messages.HELP_APPROVED_ONLY,
    )
    write.add_argument(
        "--dry-run",
        dest="dry-run",
        action="store_true",
        help=messages.HELP_WRITE_DRY_RUN,
    )
    write.add_argument("--check", action="store_true", help=messages.HELP_WRITE_CHECK)
    write.add_argument("--config", type=Path, help=messages.HELP_CONFIG)
    return parser


def settings_for(arguments: argparse.Namespace) -> dict[str, ConfigValue]:
    """The command line over the --config file (decision 0020), then checked."""
    settings: dict[str, ConfigValue] = {}
    options = COMMAND_OPTIONS[arguments.command]
    if arguments.config is not None:
        settings = load_config(arguments.config, options)
    given = vars(arguments)
    for name, kind in options.items():
        value = given[name]
        if value is True or (kind is str and value is not None):
            settings[name] = value
    for name in ("site", "course-shortname"):
        if name not in settings:
            raise UsageError(messages.ERR_MISSING.format(name=name))
        if not str(settings[name]).strip():
            raise UsageError(messages.ERR_BLANK.format(name=name))
    if settings["site"] not in {site.value for site in Site}:
        raise UsageError(messages.ERR_BAD_SITE.format(sites=", ".join(Site)))
    if settings.get("dry-run") and settings.get("check"):
        raise UsageError(messages.ERR_BOTH_MODES)
    return settings


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    transport: Callable[[], MoodleTransport] = HttpTransport,
    out: TextIO | None = None,
    err: TextIO | None = None,
    connect: Callable[[str], Any] | None = None,
) -> int:
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err
    try:
        arguments = build_parser().parse_args(argv)
        settings = settings_for(arguments)
        env = os.environ if environ is None else environ
        if arguments.command == "write":
            return write_cli.run(
                settings, env, transport, connect or _connect_database, stdout, stderr
            )
        if not (settings.get("dry-run") or settings.get("check")):
            return _queue(
                settings,
                env,
                transport,
                connect or _connect_database,
                stdout,
                stderr,
            )
        return _run(settings, env, transport, stdout, stderr)
    except (UsageError, SettingsError) as error:
        print(error, file=stderr)
        return EXIT_ERROR
    except MoodleError as error:
        print(
            error, file=stderr
        )  # the library's fixed messages hold no token or address
        return EXIT_ERROR
    except Exception as error:  # an unexpected failure is named by class only
        print(messages.ERR_UNEXPECTED.format(kind=type(error).__name__), file=stderr)
        return EXIT_ERROR


def _run(
    settings: Mapping[str, ConfigValue],
    environ: Mapping[str, str],
    transport: Callable[[], MoodleTransport],
    out: TextIO,
    err: TextIO,
) -> int:
    client = MoodleClient(load_site(str(settings["site"]), environ), transport())
    course = find_course(client, shortname=str(settings["course-shortname"]))
    if course is None:
        print(messages.ERR_COURSE_NOT_FOUND, file=err)
        return EXIT_PROBLEMS if settings.get("check") else EXIT_ERROR
    assignments = get_assignments(client, course.id)
    ids = plan_fetch(course, assignments, {}).assignment_ids_to_read()
    rows = get_submissions(client, ids) if ids else {}
    # Only --dry-run downloads report files; --check tests that Moodle answers.
    read_file = None if settings.get("check") else file_reader(client)
    plan = plan_fetch(course, assignments, rows, read_file)
    if settings.get("check"):
        print(
            messages.CHECK_OK.format(
                assignments=plan.assignment_count,
                to_grade=plan.to_grade_count,
                submissions=plan.submission_count,
            ),
            file=out,
        )
        return EXIT_OK
    _print_plan(plan, out)
    return EXIT_OK


def _connect_database(url: str) -> Any:
    from .worker import (
        connect_database,
    )  # the worker's settings: statement timeout, keepalives

    return connect_database(url)


def _queue(
    settings: Mapping[str, ConfigValue],
    environ: Mapping[str, str],
    transport: Callable[[], MoodleTransport],
    connect: Callable[[str], Any],
    out: TextIO,
    err: TextIO,
) -> int:
    """Queue a fetch job for the worker. A fetch of the course that is still queued or running
    is returned instead of a second one."""
    url = environ.get("GRADING_DATABASE_URL", "").strip()
    if not url.startswith(("postgresql://", "postgres://")):
        raise UsageError(messages.FETCH_NO_DATABASE)
    site = str(settings["site"])
    client = MoodleClient(load_site(site, environ), transport())
    course = find_course(client, shortname=str(settings["course-shortname"]))
    if course is None:
        print(messages.ERR_COURSE_NOT_FOUND, file=err)
        return EXIT_ERROR
    try:
        database = connect(url)
    except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
        print(messages.FETCH_DATABASE_DOWN.format(kind=type(error).__name__), file=err)
        return EXIT_ERROR
    with database:
        job, fresh = queue_course_fetch(
            database,
            load_queue_settings(environ),
            site,
            course.id,
            REQUESTED_BY,
        )
    if fresh:
        print(
            messages.FETCH_QUEUED.format(
                id=job.id,
                course_id=course.id,
                shortname=_clean(course.shortname, out),
                site=site,
            ),
            file=out,
        )
    else:
        print(
            messages.FETCH_ALREADY_QUEUED.format(
                id=job.id, course_id=course.id, site=site, status=job.status
            ),
            file=out,
        )
    return EXIT_OK


def _print_plan(plan: FetchPlan, out: TextIO) -> None:
    print(messages.DRY_RUN_HEADER, file=out)
    print(
        messages.DRY_RUN_COURSE.format(
            course_id=plan.course.id,
            shortname=_clean(plan.course.shortname, out),
            assignments=plan.assignment_count,
            to_grade=plan.to_grade_count,
            submissions=plan.submission_count,
        ),
        file=out,
    )
    for assignment in plan.assignments:
        status = messages.STATUS_TEXT[assignment.status]
        print(
            messages.DRY_RUN_ASSIGNMENT.format(
                cmid=assignment.cmid, name=_clean(assignment.name, out), status=status
            ),
            file=out,
        )
        table_line = _table_line(assignment)
        if table_line is not None:
            print(table_line, file=out)
        for row in assignment.submissions:
            parts = "".join(f"; {name} {code}" for name, code in row.parts.items())
            print(
                messages.DRY_RUN_SUBMISSION.format(
                    user_id=row.user_id,
                    attempt=row.attempt_number,
                    status=messages.STATUS_TEXT[row.status],
                    parts=parts,
                ),
                file=out,
            )
    print(messages.DRY_RUN_FOOTER, file=out)


def _table_line(assignment: AssignmentPlan) -> str | None:
    """What was read of the marking table: counts, a reason code and a row number only, never the
    table's text (it comes from Moodle)."""
    table, problem = assignment.marking_table, assignment.table_problem
    if problem is not None:
        where = (
            messages.DRY_RUN_TABLE_ROW.format(row=problem.row) if problem.row else ""
        )
        return messages.DRY_RUN_TABLE_PROBLEM.format(code=problem.code, where=where)
    if table is None:
        return None
    values = {"criteria": len(table.criteria), "points": table.points_total}
    if assignment.status == "grade_scale_mismatch":
        return messages.DRY_RUN_TABLE_TOTAL.format(
            max_grade=assignment.max_grade, **values
        )
    return messages.DRY_RUN_TABLE.format(**values)


def _clean(text: str, out: TextIO) -> str:
    """Moodle's text with every control character replaced, so it cannot move the cursor or
    start a new line in the terminal, and with every character the output's encoding cannot hold
    replaced, so a name such as "Week 1 \u2192 RAG" cannot stop the run (review on #397)."""
    printable = "".join(char if char.isprintable() else "?" for char in text)
    encoding = getattr(out, "encoding", None) or "utf-8"
    try:
        return printable.encode(encoding, errors="replace").decode(encoding)
    except LookupError:  # an encoding Python does not know: keep ASCII only
        return printable.encode("ascii", errors="replace").decode("ascii")

"""`python -m grading.worker <kind>`: run a grading worker (design §6.2, §6.4; §13 rows 15, 16).

    python -m grading.worker fetch                # claim and run fetch jobs until SIGTERM or Ctrl+C
    python -m grading.worker fetch --dry-run      # list the fetch jobs it would claim; claims nothing
    python -m grading.worker fetch --check        # settings, database, and Moodle for queued jobs
    python -m grading.worker http_check           # test demo links (never reaches Moodle)
    python -m grading.worker http_check --check   # settings and database
    python -m grading.worker draft                # draft versions with one model call each
    python -m grading.worker draft --check        # model settings, database, call log; no model call

Exit codes (PRD OPS-05): 0 OK, 1 problems found (--check), 2 error. `--config <file>` gives the
same options as a YAML file (decision 0020). Undo: stop the worker; what a fetch stored is removed
with the SQL in the module README.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any, NoReturn, TextIO

from moodle_ws import (
    MoodleClient,
    MoodleError,
    MoodleTransport,
    find_course,
    load_site,
)
from moodle_ws.http_transport import HttpTransport, load_limits

import model_interface as model
from model_interface import config as model_config

from . import messages
from .config import ConfigValue, load_config
from .errors import UsageError
from .jobs.draft_job import DRAFT_MAX_RUN_S, draft_handler
from .check_jobs import load_wait_s, queue_waiting_drafts
from .jobs.fetch_job import FETCH_MAX_RUN_S, fetch_handler
from .jobs.http_check_job import HTTP_CHECK_MAX_RUN_S, http_check_handler
from .jobs.similarity_job import SIMILARITY_MAX_RUN_S, similarity_handler
from .excerpts import load_excerpt_settings
from .similarity.settings import SimilaritySettings, load_similarity_settings
from .jobs.write_job import (
    WRITE_MAX_RUN_S,
    end_lost_writes,
    lost_after_s,
    write_handler,
)
from .jobs.queue import SettingsError, load_queue_settings
from .jobs.runner import Runner, stop_on_signals
from .web.logs import configure_logging

EXIT_OK, EXIT_PROBLEMS, EXIT_ERROR = 0, 1, 2
KINDS = ("fetch", "http_check", "write", "draft", "similarity")
OPTIONS: Mapping[str, type] = {"dry-run": bool, "check": bool}
_QUEUED_AND_DUE = "status = 'queued' AND run_after <= now()"
_LEASE_RAN_OUT = "status = 'running' AND lease_expires_at < now()"


def claimable(kind: str) -> str:
    """The jobs of `kind` that `JobQueue.claim` would take, as a WHERE clause (one %s: the kind).

    Queued and due, or running with a lease that ran out; but a `write` job is never reclaimed
    (`claim` leaves out `type = 'write'` with an expired lease; B4 R11): it is left for the
    mentor, so only a queued one counts (review on #468).
    """
    if kind == "write":
        return f"type = %s AND {_QUEUED_AND_DUE}"
    return f"type = %s AND (({_QUEUED_AND_DUE}) OR ({_LEASE_RAN_OUT}))"


Connect = Callable[[str], Any]
# A query that runs longer is cancelled (a fetch's statements each take milliseconds): without it a
# query that hangs would hold the worker, which no time limit can stop (review on #413). Proposed.
STATEMENT_TIMEOUT_MS = 30_000


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise UsageError(messages.WORKER_BAD_USAGE)


def connect_database(url: str) -> Any:
    """An autocommit connection whose queries time out and whose dead peer is noticed. A query
    cancelled by the timeout raises `psycopg.OperationalError`, which the jobs treat as a database
    that dropped: the job is tried again."""
    import psycopg  # only a worker with a database needs the driver

    return psycopg.connect(
        url,
        autocommit=True,
        connect_timeout=10,
        options=f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
        # TCP keepalives notice a database host that went away without closing the connection.
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=3,
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    connect: Connect = connect_database,
    transport: Callable[[], MoodleTransport] = HttpTransport,
    out: TextIO | None = None,
    err: TextIO | None = None,
    stop: threading.Event | None = None,
) -> int:
    env = os.environ if environ is None else environ
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err
    try:
        parser = _Parser(
            prog="python -m grading.worker", description=messages.WORKER_HELP
        )
        parser.add_argument("kind", choices=KINDS)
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
            raise UsageError(messages.WORKER_NO_DATABASE)
        queue_settings = load_queue_settings(env)
        # A wrong value stops the worker at the start, not per job.
        load_excerpt_settings(env)
        sandbox_wait_s = load_wait_s(env)
        similarity = load_similarity_settings(env)
    except (UsageError, SettingsError) as error:
        print(error, file=stderr)
        return EXIT_ERROR
    kind = arguments.kind
    if settings.get("check"):
        if kind == "http_check":
            return _check_http(url, connect, stdout, stderr)
        if kind == "draft":
            return _check_draft(url, connect, env, stdout, stderr)
        if kind == "similarity":
            return _check_similarity(url, connect, similarity, stdout, stderr)
        return _check(kind, url, connect, transport, env, stdout, stderr)
    if settings.get("dry-run"):
        return _dry_run(kind, url, connect, stdout, stderr)
    configure_logging(env.get("GRADING_LOG_LEVEL", "INFO").strip().upper() or "INFO")
    if stop is None:
        stop = threading.Event()
        stop_on_signals(stop)
    before_claim = None
    if kind == "http_check":
        handlers: Any = {
            "http_check": http_check_handler(
                lambda: connect(url), settings=queue_settings
            )
        }
        limit = HTTP_CHECK_MAX_RUN_S
    elif kind == "write":
        try:
            lost_after = lost_after_s(load_limits(env))
        except (
            MoodleError
        ) as error:  # a bad MOODLE_WS_TIMEOUT_S or MOODLE_WS_DEADLINE_S
            print(str(error), file=stderr)
            return EXIT_ERROR
        database = _open(url, connect, stderr)
        if database is None:
            return EXIT_ERROR
        with database:
            # Attempts a stopped worker left open become unknown, once no send can still be running.
            end_lost_writes(database, lost_after)
        handlers = {"write": write_handler(lambda: connect(url), transport, env)}
        limit = WRITE_MAX_RUN_S
    elif kind == "draft":
        # The sandbox host cannot queue a draft, so this worker does once a run's checks are in. Also
        # with the flag off: jobs queued while it was on must not leave their drafts waiting.
        before_claim = partial(
            queue_waiting_drafts, settings=queue_settings, wait_s=sandbox_wait_s
        )
        # Every model call is logged to shared.model_calls on a connection of its own (PRD B5.3).
        # The hosted spend cap reads the recorded spend on another connection of its own (design §4.2).
        try:
            model.configure_call_logger(model.PostgresCallLogger(connect(url)))
            model.configure_spend_source(model.PostgresSpendSource(connect(url)))
        except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
            print(
                messages.WORKER_DATABASE_DOWN.format(kind=type(error).__name__),
                file=stderr,
            )
            return EXIT_ERROR
        handlers = {"draft": draft_handler(lambda: connect(url))}
        limit = DRAFT_MAX_RUN_S
    elif kind == "similarity":
        handlers = {"similarity": similarity_handler(lambda: connect(url), similarity)}
        limit = SIMILARITY_MAX_RUN_S
    else:
        handlers = {"fetch": fetch_handler(lambda: connect(url), transport, env)}
        limit = FETCH_MAX_RUN_S
    Runner(
        kind,
        handlers,
        lambda: connect(url),
        queue_settings,
        stop=stop,
        max_run_s=limit,
        before_claim=before_claim,
    ).run()
    return EXIT_OK


def _open(url: str, connect: Connect, err: TextIO) -> Any | None:
    try:
        return connect(url)
    except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
        print(messages.WORKER_DATABASE_DOWN.format(kind=type(error).__name__), file=err)
        return None


def _dry_run(kind: str, url: str, connect: Connect, out: TextIO, err: TextIO) -> int:
    database = _open(url, connect, err)
    if database is None:
        return EXIT_ERROR
    with database:
        rows = database.execute(
            "SELECT id, site_id, moodle_course_id, attempts, max_attempts FROM grading.job "
            f"WHERE {claimable(kind)} ORDER BY run_after, created_at",
            (kind,),
        ).fetchall()
    print(messages.WORKER_DRY_RUN.format(count=len(rows), kind=kind), file=out)
    for job_id, site, course, attempts, most in rows:
        print(
            messages.WORKER_DRY_RUN_JOB.format(
                id=job_id, site=site, course=course, attempt=attempts + 1, most=most
            ),
            file=out,
        )
    return EXIT_OK


def _check(
    kind: str,
    url: str,
    connect: Connect,
    transport: Callable[[], MoodleTransport],
    env: Mapping[str, str],
    out: TextIO,
    err: TextIO,
) -> int:
    database = _open(url, connect, err)
    if database is None:
        return EXIT_PROBLEMS
    with database:
        courses = database.execute(
            "SELECT DISTINCT site_id, moodle_course_id FROM grading.job "
            f"WHERE {claimable(kind)} ORDER BY 1, 2",
            (kind,),
        ).fetchall()
        database.execute("SELECT count(*) FROM grading.worker_heartbeat").fetchone()
    problems = 0
    for site, course in courses:
        try:
            found = find_course(
                MoodleClient(load_site(site, env), transport()), course_id=int(course)
            )
        except (
            MoodleError
        ) as error:  # the library's fixed messages hold no token or address
            print(
                messages.WORKER_CHECK_MOODLE.format(
                    site=site, course=course, error=error
                ),
                file=err,
            )
            problems += 1
            continue
        if found is None:
            print(
                messages.WORKER_CHECK_NO_COURSE.format(site=site, course=course),
                file=err,
            )
            problems += 1
    if problems:
        return EXIT_PROBLEMS
    print(messages.WORKER_CHECK_OK.format(courses=len(courses), kind=kind), file=out)
    return EXIT_OK


def _check_http(url: str, connect: Connect, out: TextIO, err: TextIO) -> int:
    """The http_check worker never reaches Moodle: settings, the database and its tables."""
    database = _open(url, connect, err)
    if database is None:
        return EXIT_PROBLEMS
    with database:
        waiting = database.execute(
            f"SELECT count(*) FROM grading.job WHERE {claimable('http_check')}",
            ("http_check",),
        ).fetchone()[0]
        database.execute("SELECT count(*) FROM grading.submission_check").fetchone()
        database.execute("SELECT count(*) FROM grading.worker_heartbeat").fetchone()
    print(messages.WORKER_CHECK_OK_HTTP.format(count=waiting), file=out)
    return EXIT_OK


def _check_draft(
    url: str, connect: Connect, env: Mapping[str, str], out: TextIO, err: TextIO
) -> int:
    """The model provider settings, the database, and the model call log; calls no model."""
    try:
        provider = model_config.provider_from_env(env, "MODEL_PROVIDER")
    except model_config.ConfigError as error:
        print(error, file=err)
        return EXIT_PROBLEMS
    database = _open(url, connect, err)
    if database is None:
        return EXIT_PROBLEMS
    with database:
        waiting = database.execute(
            f"SELECT count(*) FROM grading.job WHERE {claimable('draft')}", ("draft",)
        ).fetchone()[0]
        # The account may only add to the call log (grading_app_role.sql), so ask whether it can,
        # without reading the log.
        (can_log,) = database.execute(
            "SELECT has_table_privilege('shared.model_calls', 'INSERT')"
        ).fetchone()
        # A hosted call is refused unless the recorded spend can be read (design §4.2): ask whether
        # the account may call both functions the spend source uses (the spend sum and the count of
        # unreconciled unknown-cost attempts), which exist only after shared migration 0004.
        can_read_spend = True
        if provider == "hosted":
            (can_read_spend,) = database.execute(
                "SELECT bool_and(CASE WHEN to_regprocedure(f) IS NULL THEN false "
                "ELSE has_function_privilege(f, 'EXECUTE') END) "
                "FROM unnest(ARRAY['shared.hosted_spend_usd()', "
                "'shared.hosted_unreconciled_attempts()']) AS f"
            ).fetchone()
        database.execute("SELECT count(*) FROM grading.draft_set").fetchone()
    if not can_log:
        print(messages.WORKER_CHECK_NO_MODEL_LOG, file=err)
        return EXIT_PROBLEMS
    if not can_read_spend:
        print(messages.WORKER_CHECK_NO_SPEND, file=err)
        return EXIT_PROBLEMS
    print(
        messages.WORKER_CHECK_OK_DRAFT.format(count=waiting, provider=provider),
        file=out,
    )
    return EXIT_OK


def _check_similarity(
    url: str, connect: Connect, settings: SimilaritySettings, out: TextIO, err: TextIO
) -> int:
    """The similarity worker never reaches Moodle or a model: settings and its tables."""
    database = _open(url, connect, err)
    if database is None:
        return EXIT_PROBLEMS
    with database:
        waiting = database.execute(
            f"SELECT count(*) FROM grading.job WHERE {claimable('similarity')}",
            ("similarity",),
        ).fetchone()[0]
        database.execute(
            "SELECT count(*) FROM grading.similarity_fingerprint"
        ).fetchone()
        database.execute("SELECT count(*) FROM grading.similarity_flag").fetchone()
    print(
        messages.WORKER_CHECK_OK_SIMILARITY.format(
            count=waiting,
            method=settings.method.version,
            most=settings.max_cohort,
        ),
        file=out,
    )
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

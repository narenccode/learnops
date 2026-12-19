"""`python -m grading write` (FR-G-06; design §6.2, §10.1; PRD OPS-05).

    python -m grading write --site moodle53 --course-shortname <name> --approved-only [--dry-run | --check]

It never sends a grade itself: a normal run queues one `write` job per version that passes every
precondition, and the write worker (`python -m grading.worker write`) sends it, checking every
precondition again just before the Moodle call. Without `--approved-only` it refuses to run (exit 2):
a command that could send an unapproved draft does not exist (design §6.2).

Each version of the course that is not `stale` and has a usable draft set is assessed with the
worker's own `check_preconditions`, so the plan and the write never disagree:
* `ready`: every precondition passes; a normal run queues it;
* `waiting`: not every criterion is approved yet (or there is no usable draft): not a problem;
* `refused`: a precondition fails, with its code (for example `submission_changed`);
* `done`: this approval is already queued or written (the job key is the attempt's key, so the
  same approval is never queued twice).

`--dry-run` lists every version with its result, the grade it would write and the grade before;
`--check` lists only the refused ones (exit 0 if none, 1 if any). Both are read-only: their database
session is read-only, and nothing is queued, sent or marked stale.

The output holds ids, grades, states and reason codes only: never feedback text, submission text,
names or the token. Undo: before the worker runs, cancel the queued job (README); after a write, the
mentor undoes the grade in Moodle (the guide, #186).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final, TextIO

from audit_log import AuditEntry, record
from moodle_ws import MoodleClient, MoodleTransport, find_course, load_site

from . import messages
from .config import ConfigValue
from .errors import UsageError
from .jobs.queue import Database, JobQueue, JobRequest, load_queue_settings
from .jobs.write_job import (
    NotWritable,
    Plan,
    approved_version,
    check_preconditions,
    grade_text,
)

EXIT_OK, EXIT_PROBLEMS, EXIT_ERROR = 0, 1, 2
REQUESTED_BY: Final = (
    "cli:grading-write"  # `grading.job.requested_by`: the command, not a person
)
AUDIT_ACTOR: Final = "system:grading-cli"
# Not yet approved: a version on its way through review, not a problem for --check.
WAITING: Final = frozenset({"not_approved", "no_draft"})


@dataclass(frozen=True)
class Assessed:
    version_id: uuid.UUID
    learner: int
    result: str  # ready, waiting, refused, done
    code: str = ""  # the precondition that failed, or the existing job's status
    plan: Plan | None = None
    job_id: uuid.UUID | None = None
    # An earlier write attempt's status and error code, for a version already queued.
    attempt: tuple[str, str | None] | None = None


def candidates(
    database: Database, site_id: str, course_id: int
) -> list[tuple[uuid.UUID, int]]:
    """The course's versions that are not stale and have a usable draft set."""
    rows = database.execute(
        "SELECT v.id, v.learner_ref FROM grading.submission_version v "
        "WHERE v.site_id = %s AND v.moodle_course_id = %s AND v.state <> 'stale' "
        "AND EXISTS (SELECT 1 FROM grading.draft_set d WHERE d.version_id = v.id "
        "AND d.status = 'ok') ORDER BY v.learner_ref, v.created_at",
        (site_id, course_id),
    ).fetchall()
    return [(row[0], int(row[1])) for row in rows]


def assess(
    client: MoodleClient,
    database: Database,
    course_id: int,
    version_id: uuid.UUID,
    learner: int,
) -> Assessed:
    """One version's result. Reads only: a changed submission is reported, not marked stale."""
    try:
        key = approved_version(
            database, version_id
        ).key  # grading-side, before any Moodle read
    except NotWritable as refused:
        result = "waiting" if refused.code in WAITING else "refused"
        return Assessed(version_id, learner, result, refused.code)
    existing = database.execute(
        "SELECT id, status FROM grading.job WHERE idempotency_key = %s", (key,)
    ).fetchone()
    if existing is not None:
        tried = database.execute(
            "SELECT status, error_code FROM grading.write_attempt WHERE idempotency_key = %s",
            (key,),
        ).fetchone()
        return Assessed(
            version_id,
            learner,
            "done",
            str(existing[1]),
            job_id=existing[0],
            attempt=None if tried is None else (str(tried[0]), tried[1]),
        )
    try:
        plan = check_preconditions(client, database, course_id, version_id)
    except NotWritable as refused:
        return Assessed(version_id, learner, "refused", refused.code)
    return Assessed(version_id, learner, "ready", plan=plan)


def run(
    settings: Mapping[str, ConfigValue],
    environ: Mapping[str, str],
    transport: Callable[[], MoodleTransport],
    connect: Callable[[str], Any],
    out: TextIO,
    err: TextIO,
) -> int:
    if not settings.get("approved-only"):
        raise UsageError(messages.WRITE_NEEDS_APPROVED_ONLY)
    url = environ.get("GRADING_DATABASE_URL", "").strip()
    if not url.startswith(("postgresql://", "postgres://")):
        raise UsageError(messages.WRITE_NO_DATABASE)
    queue_settings = load_queue_settings(environ)
    site = str(settings["site"])
    client = MoodleClient(load_site(site, environ), transport())
    course = find_course(client, shortname=str(settings["course-shortname"]))
    if course is None:
        print(messages.ERR_COURSE_NOT_FOUND, file=err)
        return EXIT_ERROR
    read_only = bool(settings.get("dry-run") or settings.get("check"))
    try:
        database = connect(url)
    except Exception as error:  # noqa: BLE001 - the driver's text can hold the address
        print(messages.WRITE_DATABASE_DOWN.format(kind=type(error).__name__), file=err)
        return EXIT_ERROR
    with database:
        if read_only:  # CLAUDE.md rule 9: the database itself refuses any change
            database.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        results = [
            assess(client, database, course.id, version, learner)
            for version, learner in candidates(database, site, course.id)
        ]
        if settings.get("check"):
            return _check(results, out)
        if settings.get("dry-run"):
            _print_plan(results, site, course.id, out)
            return EXIT_OK
        return _queue(database, queue_settings, results, site, course.id, out)


def _check(results: list[Assessed], out: TextIO) -> int:
    refused = [r for r in results if r.result == "refused"]
    for item in refused:
        print(_line(item), file=out)
    ready = sum(r.result == "ready" for r in results)
    if refused:
        print(
            messages.WRITE_CHECK_PROBLEMS.format(refused=len(refused), ready=ready),
            file=out,
        )
        return EXIT_PROBLEMS
    print(messages.WRITE_CHECK_OK.format(ready=ready), file=out)
    return EXIT_OK


def _print_plan(
    results: list[Assessed], site: str, course_id: int, out: TextIO
) -> None:
    counts = {
        k: sum(r.result == k for r in results)
        for k in ("ready", "waiting", "refused", "done")
    }
    print(
        messages.WRITE_PLAN_HEADER.format(course_id=course_id, site=site, **counts),
        file=out,
    )
    for item in results:
        print(_line(item), file=out)


def _line(item: Assessed) -> str:
    if item.result == "ready" and item.plan is not None:
        approved, before = item.plan.approved, item.plan.before
        return messages.WRITE_PLAN_READY.format(
            version=item.version_id,
            learner=item.learner,
            grade=grade_text(approved.total),
            points=approved.points,
            comment=len(approved.comment()),
            before_grade=before.grade
            if before.grade is not None
            else ("none" if before.grade_read else "not readable"),
            before_state=before.state or "not readable",
        )
    if item.result == "done":
        return messages.WRITE_PLAN_DONE.format(
            version=item.version_id,
            learner=item.learner,
            job=item.job_id,
            status=item.code,
            attempt=_attempt(item.attempt),
        )
    template = (
        messages.WRITE_PLAN_WAITING
        if item.result == "waiting"
        else messages.WRITE_PLAN_REFUSED
    )
    return template.format(
        version=item.version_id, learner=item.learner, code=item.code
    )


def _attempt(attempt: tuple[str, str | None] | None) -> str:
    """The earlier attempt's outcome; for a send the gate stopped, what to do (Akshita on #468)."""
    if attempt is None:
        return ""
    status, code = attempt
    if code is None:
        return messages.WRITE_PLAN_ATTEMPT.format(status=status)
    text = messages.WRITE_PLAN_ATTEMPT_CODE.format(status=status, code=code)
    return f"{text}. {messages.WRITE_SEND_STOPPED}" if code == "send_stopped" else text


def _queue(
    database: Database,
    queue_settings: Any,
    results: list[Assessed],
    site: str,
    course_id: int,
    out: TextIO,
) -> int:
    """One write job per ready version, the version moved to `write_queued` with it, and one audit
    entry for the run (ids and counts only)."""
    run_id, queue, queued = uuid.uuid4(), JobQueue(database, queue_settings), []
    for item in results:
        if item.result != "ready" or item.plan is None:
            continue
        approved = item.plan.approved
        with database.transaction():
            job = queue.enqueue(
                JobRequest(
                    run_id=run_id,
                    type="write",
                    site_id=site,
                    moodle_course_id=course_id,
                    idempotency_key=approved.key,  # the attempt's key: one job per approval
                    version_id=approved.version_id,
                    requested_by=REQUESTED_BY,
                )
            )
            if job.run_id == run_id:  # queued now, not an earlier job with the same key
                database.execute(
                    "UPDATE grading.submission_version SET state = 'write_queued' "
                    "WHERE id = %s AND state <> 'stale'",
                    (approved.version_id,),
                )
                queued.append(job.id)
    if queued:
        with database.transaction():
            record(
                database,
                AuditEntry(
                    module="grading",
                    actor=AUDIT_ACTOR,
                    action="write.queue",
                    object_ids={
                        "run": str(run_id),
                        "site": site,
                        "course": course_id,
                        "jobs": len(queued),
                    },
                ),
            )
    for job_id in queued:
        print(messages.WRITE_QUEUED_JOB.format(id=job_id), file=out)
    print(
        messages.WRITE_QUEUED.format(
            queued=len(queued),
            refused=sum(r.result == "refused" for r in results),
            waiting=sum(r.result == "waiting" for r in results),
            done=sum(r.result == "done" for r in results),
            course_id=course_id,
            site=site,
        ),
        file=out,
    )
    return EXIT_OK

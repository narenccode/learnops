"""The `fetch` job (FR-G-01; design §5.1, §5.2, §5.4; §13 row 15): read one course from Moodle and
store what a later step grades.

The rules of what a fetch takes are `grading.fetch`'s (merged in #397, #401, #403); this module only
stores their result:
* An assignment is stored only when a mentor has confirmed its `cmid` as a B1 assignment
  (`grading.assignment_key`; guide, #186). Moodle does not give the service account the
  assignment's idnumber, so without that row the tool cannot know which B1 assignment it is; the
  assignment is counted as not confirmed and nothing of it is read further.
* Every assignment the fetch sees, confirmed or not, is saved in `grading.course_assignment`
  (name, status, maximum grade, number of criteria), so the mentor's confirmation page can list
  them without calling Moodle.
* Its marking table is kept once per SHA-256 of its parsed form (`marking_table_snapshot`).
* Each submission the plan marks "to_grade" becomes one `submission_version`, keyed by
  `<attempt number>:<time modified>`; the same version fetched again is left as it is (a job may
  run more than once), and a resubmission is a new row. `moodle_snapshot` holds the Moodle fields
  that identify the attempt, its marking state and which parts were found: never submission text.
* A new version's report gets its similarity fingerprint (design §3.1): word shingles of the full
  report text, computed here in memory; only hashes with line numbers are stored, never the text.
  A report shorter than one shingle is stored as "not checked"; no report, no fingerprint.
* A resubmission marks the learner's older versions `stale` (FR-G-08): they keep their drafts and
  approvals, and nothing drafts, decides or writes on them again. A new version starts its own
  checks (an http_check job, or a stored result when there is no demo link) and its draft follows.
* Not yet: README excerpts from the sandbox.

Moodle being unreachable, or the database dropping, asks for a retry; anything else Moodle refuses
fails the job with a stable code. One transaction per assignment.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from contracts import MarkingTable
from moodle_ws import (
    MoodleClient,
    MoodleError,
    MoodleTransport,
    MoodleUnreachable,
    Submission,
    find_course,
    get_assignments,
    get_submissions,
    load_site,
)

from ..check_config import CheckConfig
from ..check_jobs import SandboxChecks, enqueue_check_job, sandbox_checks
from ..excerpts import ExcerptSettings, excerpt, load_excerpt_settings
from ..similarity.fingerprint import Method, report_fingerprint
from ..similarity.settings import SimilaritySettings, load_similarity_settings
from ..fetch import AssignmentPlan, SubmissionPlan, file_reader, plan_fetch
from .draft_job import queue_draft
from .similarity_job import queue_similarity
from .queue import (
    Database,
    Job,
    JobQueue,
    JobRequest,
    QueueSettings,
    load_queue_settings,
    still_held,
)
from .runner import Failed, Handler, JobContext, Retry

# Evidence for an http_ok check that could not run: the reason code, never the submission's text.
NO_REPOSITORY_EVIDENCE: Final = (
    "No usable repository link in the submission ({reason})."
)
NO_DEMO_EVIDENCE: Final = "No demo link was read from the submission ({reason})."
# Proposed: well above a course of a few hundred submissions, each a few Moodle calls.
FETCH_MAX_RUN_S: Final = 600.0
# Moodle's assignment name field holds at most 255 characters (course_assignment's check).
NAME_MAX_CHARS: Final = 255
# MoodleError subclass name -> the job's error code. Anything not listed is `moodle_error`.
_MOODLE_CODES: Final = {
    "TokenInvalid": "moodle_token_invalid",
    "PermissionDenied": "moodle_permission_denied",
    "FunctionNotAllowed": "moodle_function_not_allowed",
    "NotSupported": "moodle_not_supported",
    "UnexpectedResponse": "moodle_unexpected_response",
    "InvalidParameters": "moodle_invalid_parameters",
    "MoodleConfigError": "moodle_site_not_configured",
}


@dataclass(frozen=True)
class FetchSummary:
    stored: int  # new submission versions
    already_stored: int
    not_confirmed: int  # assignments to grade with no confirmed B1 idnumber


def table_json(table: MarkingTable) -> dict[str, Any]:
    """The parsed table as stored (design §4.3b): criteria, points, full-marks text and checks."""
    return {
        "points_total": table.points_total,
        "criteria": [
            {
                "name": c.name,
                "points": c.points,
                "full_marks_when": c.full_marks_when,
                "checks": [{"name": k.name, "argument": k.argument} for k in c.checks],
            }
            for c in table.criteria
        ],
    }


def table_hash(parsed: Mapping[str, Any]) -> str:
    """SHA-256 of a canonical JSON form, so the same table always has the same hash."""
    canonical = json.dumps(
        parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def queue_course_fetch(
    database: Database,
    settings: QueueSettings,
    site_id: str,
    course_id: int,
    requested_by: str,
) -> tuple[Job, bool]:
    """(the job, whether it is new). A fetch of the course that is still queued or running is
    returned instead of a second one, so a double click or a mentor and `grading fetch` at once
    share it; once it has finished, the next request queues a new run (review on #420). The key is
    design §5.3's `fetch:<site>:<course>:<assignment>:<run>`, with `all` for a whole course.

    A transaction-scoped advisory lock per course makes the look-then-queue safe when requests
    arrive at once; it opens its own transaction, or joins the caller's."""
    with database.transaction():
        database.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"grading.fetch:{site_id}:{course_id}",),
        )
        queue = JobQueue(database, settings)
        running = queue.active("fetch", site_id, course_id)
        if running is not None:
            return running, False
        run_id = uuid.uuid4()
        job = queue.enqueue(
            JobRequest(
                run_id=run_id,
                type="fetch",
                site_id=site_id,
                moodle_course_id=course_id,
                idempotency_key=f"fetch:{site_id}:{course_id}:all:{run_id}",
                requested_by=requested_by,
            )
        )
        return job, True


def version_key(submission: Submission) -> str:
    return f"{submission.attempt_number}:{submission.time_modified}"


def fetch_course(
    client: MoodleClient,
    database: Database,
    site_id: str,
    course_id: int,
    keep_going: Callable[[], bool] = lambda: True,
    *,
    lease_held: Callable[[], bool] | None = None,
    job: Job | None = None,
    queue_settings: QueueSettings | None = None,
    excerpt_settings: ExcerptSettings | None = None,
    similarity_settings: SimilaritySettings | None = None,
    sandbox: SandboxChecks | None = None,
) -> FetchSummary:
    """Read the course and store its confirmed assignments. `keep_going` is asked between
    assignments, so a job that lost its lease stops early. `job` is the fetch job, named by the
    check runs it starts; `queue_settings` are for the http_check jobs it queues."""
    course = find_course(client, course_id=course_id)
    if course is None:
        raise Failed("course_not_found")
    assignments = get_assignments(client, course.id)
    keys = _confirmed(database, site_id, course.id)
    config = sandbox.config(site_id, course.shortname) if sandbox else None
    first = plan_fetch(course, assignments, {})
    wanted = [a for a in first.assignments if a.status == "to_grade"]
    if not remember_assignments(
        database, site_id, course.id, first.assignments, held=lease_held or keep_going
    ):
        return FetchSummary(0, 0, sum(1 for a in wanted if a.cmid not in keys))
    ids = [a.assignment_id for a in wanted if a.cmid in keys]
    rows = get_submissions(client, ids) if ids else {}
    plan = plan_fetch(course, assignments, rows, file_reader(client))
    stored = already = 0
    for assignment in plan.assignments:
        if assignment.status != "to_grade" or assignment.cmid not in keys:
            continue
        if not keep_going():
            break
        new, old = _store(
            database,
            site_id,
            course.id,
            keys[assignment.cmid],
            assignment,
            rows.get(assignment.assignment_id, ()),
            job,
            queue_settings or QueueSettings(),
            excerpt_settings or ExcerptSettings(),
            (similarity_settings or SimilaritySettings()).method,
            sandbox is not None,
            config,
        )
        stored, already = stored + new, already + old
    return FetchSummary(stored, already, sum(1 for a in wanted if a.cmid not in keys))


def remember_assignments(
    database: Database,
    site_id: str,
    course_id: int,
    assignments: Sequence[AssignmentPlan],
    *,
    held: Callable[[], bool] = lambda: True,
) -> bool:
    """Replace the course's saved assignment list (`grading.course_assignment`) with what this
    fetch saw, in one transaction: the confirmation page reads it, because the web service never
    calls Moodle. Course structure only. An assignment gone from Moodle leaves the list; its
    confirmed pair, if any, stays in `assignment_key`."""
    with database.transaction():
        if not held():
            return False
        database.execute(
            "DELETE FROM grading.course_assignment WHERE site_id = %s AND "
            "moodle_course_id = %s AND NOT (cmid = ANY(%s))",
            (site_id, course_id, [a.cmid for a in assignments]),
        )
        for a in assignments:
            table = a.marking_table
            criteria = (
                len(table.criteria)
                if table is not None and table.kind == "table"
                else None
            )
            database.execute(
                "INSERT INTO grading.course_assignment (site_id, moodle_course_id, cmid, name, "
                "status, max_grade, criteria) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (site_id, moodle_course_id, cmid) DO UPDATE SET "
                "name = EXCLUDED.name, status = EXCLUDED.status, "
                "max_grade = EXCLUDED.max_grade, criteria = EXCLUDED.criteria, seen_at = now()",
                (
                    site_id,
                    course_id,
                    a.cmid,
                    a.name[:NAME_MAX_CHARS],
                    a.status,
                    a.max_grade,
                    criteria,
                ),
            )
    return True


def _confirmed(database: Database, site_id: str, course_id: int) -> dict[int, str]:
    rows = database.execute(
        "SELECT cmid, b1_idnumber FROM grading.assignment_key "
        "WHERE site_id = %s AND moodle_course_id = %s",
        (site_id, course_id),
    ).fetchall()
    return {int(cmid): str(idnumber) for cmid, idnumber in rows}


def _store(
    database: Database,
    site_id: str,
    course_id: int,
    idnumber: str,
    assignment: AssignmentPlan,
    submissions: Sequence[Submission],
    job: Job | None,
    settings: QueueSettings,
    kept: ExcerptSettings,
    method: Method,
    sandboxed: bool = False,
    config: CheckConfig | None = None,
) -> tuple[int, int]:
    """(new versions, versions already stored) for one assignment, in one transaction. A new
    version's checks are started in the same transaction (`_start_checks`)."""
    table = assignment.marking_table
    if table is None:  # "to_grade" always has a table; a second check
        return 0, 0
    parsed = table_json(table)
    by_user = {s.user_id: s for s in submissions}
    new = old = 0
    with database.transaction():
        # Serialize version changes for this confirmed assignment. Without this lock, two fetches
        # that observe different attempts at once could each leave their version non-stale. An
        # advisory lock, not FOR UPDATE on the assignment_key row: a row lock needs an UPDATE grant,
        # and the application role may only read that table (grading_app_role.sql).
        database.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"grading.versions:{site_id}:{course_id}:{idnumber}",),
        )
        confirmed = database.execute(
            "SELECT id FROM grading.assignment_key WHERE site_id = %s AND "
            "moodle_course_id = %s AND b1_idnumber = %s",
            (site_id, course_id, idnumber),
        ).fetchone()
        if confirmed is None:
            raise RuntimeError(
                "confirmed assignment disappeared before its fetch was stored"
            )
        database.execute(
            "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, "
            "assignment_idnumber, table_hash, parsed) VALUES (%s, %s, %s, %s, %s::jsonb) "
            "ON CONFLICT (site_id, moodle_course_id, assignment_idnumber, table_hash) DO NOTHING",
            (site_id, course_id, idnumber, table_hash(parsed), json.dumps(parsed)),
        )
        snapshot = database.execute(
            "SELECT id FROM grading.marking_table_snapshot WHERE site_id = %s AND "
            "moodle_course_id = %s AND assignment_idnumber = %s AND table_hash = %s",
            (site_id, course_id, idnumber, table_hash(parsed)),
        ).fetchone()[0]
        for plan in assignment.submissions:
            submission = by_user.get(plan.user_id)
            if plan.status != "to_grade" or submission is None:
                continue
            snapshot_fields = {
                "attempt_number": submission.attempt_number,
                "time_modified": submission.time_modified,
                "status": submission.status,
                "grading_status": submission.grading_status,
                "parts": dict(plan.parts),  # "found" or a reason code; never the text
                "cmid": assignment.cmid,
            }
            inserted = database.execute(
                "INSERT INTO grading.submission_version (site_id, moodle_course_id, "
                "assignment_idnumber, learner_ref, version_key, moodle_snapshot, "
                "marking_table_snapshot_id) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s) "
                "ON CONFLICT (site_id, moodle_course_id, assignment_idnumber, learner_ref, "
                "version_key) DO NOTHING RETURNING id",
                (
                    site_id,
                    course_id,
                    idnumber,
                    submission.user_id,
                    version_key(submission),
                    json.dumps(snapshot_fields),
                    snapshot,
                ),
            ).fetchone()
            if inserted is None:
                old += 1
            else:
                new += 1
                _store_report_excerpt(database, inserted[0], plan, kept)
                _store_report_fingerprint(database, inserted[0], plan, method)
                latest = database.execute(
                    "SELECT id FROM grading.submission_version WHERE site_id = %s AND "
                    "moodle_course_id = %s AND assignment_idnumber = %s AND learner_ref = %s "
                    "ORDER BY split_part(version_key, ':', 1)::bigint DESC, "
                    "split_part(version_key, ':', 2)::bigint DESC LIMIT 1",
                    (site_id, course_id, idnumber, submission.user_id),
                ).fetchone()[0]
                database.execute(
                    "UPDATE grading.submission_version SET state = 'stale' WHERE site_id = %s "
                    "AND moodle_course_id = %s AND assignment_idnumber = %s AND learner_ref = %s "
                    "AND id <> %s AND state <> 'stale'",
                    (site_id, course_id, idnumber, submission.user_id, latest),
                )
                # An out-of-order Moodle response is retained as history but does not start work
                # that could later be drafted or written as if it were current.
                if inserted[0] == latest:
                    _start_checks(
                        database,
                        settings,
                        job,
                        site_id,
                        course_id,
                        inserted[0],
                        table,
                        plan,
                        sandboxed,
                        config,
                    )
        if new:
            # The cohort changed: compare it again, once per run, with the versions it is about.
            queue_similarity(
                database,
                settings,
                job.run_id if job else uuid.uuid4(),
                site_id,
                course_id,
                idnumber,
                method.version,
            )
    return new, old


def _store_report_excerpt(
    database: Database,
    version_id: uuid.UUID,
    plan: SubmissionPlan,
    kept: ExcerptSettings,
) -> None:
    """The report's scrubbed, capped excerpt for a new version (PRD C3.5; design §9.5), deleted by
    the retention job after `GRADING_RETENTION_DAYS`. Nothing is stored when no report was found."""
    if plan.report_text is None:
        return
    cut = excerpt(plan.report_text, kept.report_max_chars)
    database.execute(
        "INSERT INTO grading.submission_excerpt (version_id, source, text, truncated, expires_at) "
        "VALUES (%s, 'report', %s, %s, now() + make_interval(days => %s))",
        (version_id, cut.text, cut.truncated, kept.retention_days),
    )


def _store_report_fingerprint(
    database: Database,
    version_id: uuid.UUID,
    plan: SubmissionPlan,
    method: Method,
) -> None:
    """The report's similarity fingerprint (design §3.1), from the full text held in memory: hashes
    and line numbers only. A report too short to give one hash is "not checked", so the review view
    never reads it as "no similarity". Deleted by the retention job after `GRADING_RETENTION_DAYS`."""
    if plan.report_text is None:
        return
    found = report_fingerprint(plan.report_text, method)
    status, value = ("ok", found.to_json()) if found.marks else ("not_checked", {})
    database.execute(
        "INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, "
        "fingerprint, status) VALUES (%s, 'report', %s, %s::jsonb, %s) "
        "ON CONFLICT (version_id, kind, method_version) DO NOTHING",
        (version_id, method.version, json.dumps(value), status),
    )


def http_ok_checks(table: MarkingTable) -> list[tuple[str, str | None]]:
    """(check_key, argument) of each http_ok check: the key is `<criterion>.<check>`, both
    counted from 1 in the table (owner's proposal, #427)."""
    return [
        (f"{i}.{j}", check.argument)
        for i, criterion in enumerate(table.criteria, 1)
        for j, check in enumerate(criterion.checks, 1)
        if check.name == "http_ok"
    ]


def _start_checks(
    database: Database,
    settings: QueueSettings,
    job: Job | None,
    site_id: str,
    course_id: int,
    version_id: uuid.UUID,
    table: MarkingTable,
    plan: SubmissionPlan,
    sandboxed: bool = False,
    config: CheckConfig | None = None,
) -> None:
    """One check run for a new version whose table has a check to run. With a demo link, an
    http_check job tests it (the link is only in the job's payload); without one, the result is
    stored now: `fail` when the learner gave none or two, `error` when the text could not be
    read. Neither counts as a pass.

    With the sandbox on, the other checks join the same run as a `check` job; its draft is then queued
    by the draft worker, once the sandbox has submitted (check_jobs.queue_waiting_drafts)."""
    checks = http_ok_checks(table)
    run_id = job.run_id if job else uuid.uuid4()
    others = sandbox_checks(table) if sandboxed else []
    if not checks and not others:
        # Nothing to test here: the draft can start (its sandboxed criteria wait, checks_not_run).
        queue_draft(database, settings, run_id, site_id, course_id, version_id, None)
        return
    run = database.execute(
        "INSERT INTO grading.check_run (version_id, job_id) VALUES (%s, %s) RETURNING id",
        (version_id, job.id if job else None),
    ).fetchone()[0]
    queued_check = False
    if others and plan.repo_url is not None:
        words = None if plan.report_text is None else len(plan.report_text.split())
        enqueue_check_job(
            database, settings, run_id, site_id, course_id, version_id, run, others,
            plan.repo_url, words, config,
        )  # fmt: skip
        queued_check = True
    elif others:
        _store_without_repository(database, run, others, plan)
    if not checks:
        if not queued_check:
            queue_draft(database, settings, run_id, site_id, course_id, version_id, run)
        return
    if plan.demo_url is None:
        reason = plan.parts.get("demo", "field_missing")
        result = "fail" if reason in ("field_missing", "field_repeated") else "error"
        for key, argument in checks:
            database.execute(
                "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, "
                "check_arg, result, reason_code, evidence, learner_originated, duration_ms) "
                "VALUES (%s, %s, 'http_ok', %s, %s, %s, %s, false, 0)",
                (
                    run,
                    key,
                    argument,
                    result,
                    reason,
                    NO_DEMO_EVIDENCE.format(reason=reason),
                ),
            )
        if not queued_check:
            queue_draft(database, settings, run_id, site_id, course_id, version_id, run)
        return
    JobQueue(database, settings).enqueue(
        JobRequest(
            run_id=run_id,
            type="http_check",
            site_id=site_id,
            moodle_course_id=course_id,
            idempotency_key=f"http_check:{version_id}:{run}",
            payload={
                "check_run": str(run),
                "demo_url": plan.demo_url,
                "checks": [{"key": key, "arg": argument} for key, argument in checks],
            },
            version_id=version_id,
        )
    )


def _store_without_repository(
    database: Database,
    run: uuid.UUID,
    checks: list[dict[str, str | None]],
    plan: SubmissionPlan,
) -> None:
    """No usable repository link: nothing to clone, so the results are stored now. `word_count` needs
    no repository and is still checked."""
    reason = plan.parts.get("repository", "field_missing")
    missing = "fail" if reason in ("field_missing", "field_repeated") else "error"
    for check in checks:
        result, why, evidence = (
            missing,
            reason,
            NO_REPOSITORY_EVIDENCE.format(reason=reason),
        )
        if check["name"] == "word_count":
            wanted = str(check["arg"])
            if plan.report_text is None or not wanted.isdecimal():
                result, why, evidence = "error", "report_unreadable", ""
            else:
                words = len(plan.report_text.split())
                result = "pass" if words >= int(wanted) else "fail"
                why, evidence = "too_few_words", f"{words} words"
        database.execute(
            "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, "
            "check_arg, result, reason_code, evidence, learner_originated, duration_ms) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, false, 0)",
            (
                run,
                check["key"],
                check["name"],
                check["arg"],
                result,
                None if result == "pass" else why,
                evidence,
            ),
        )


def fetch_handler(
    connect: Callable[[], Any],
    transport: Callable[[], MoodleTransport],
    environ: Mapping[str, str],
) -> Handler:
    """The runner's handler for `fetch` jobs: its own database connection per job."""

    def handle(context: JobContext) -> None:
        job = context.job
        try:
            client = MoodleClient(load_site(job.site_id, environ), transport())
        except MoodleError as error:  # the site is not set up in the environment
            raise Failed(_moodle_code(error)) from None
        try:
            database = connect()
        except Exception as error:
            if _database_dropped(error):
                raise Retry("database_unavailable") from None
            raise
        try:
            fetch_course(
                client,
                database,
                job.site_id,
                job.moodle_course_id,
                keep_going=lambda: not context.lease_lost.is_set(),
                lease_held=lambda: (
                    not context.lease_lost.is_set()
                    and still_held(database, job, lock=True)
                ),
                job=job,
                queue_settings=load_queue_settings(environ),
                excerpt_settings=load_excerpt_settings(environ),
                similarity_settings=load_similarity_settings(environ),
                sandbox=SandboxChecks.from_env(environ),
            )
        except MoodleUnreachable:
            raise Retry("moodle_unreachable") from None
        except MoodleError as error:
            raise Failed(_moodle_code(error)) from None
        except Exception as error:
            if _database_dropped(error):
                raise Retry("database_unavailable") from None
            raise
        finally:
            close = getattr(database, "close", None)
            if close is not None:
                close()

    return handle


def _moodle_code(error: MoodleError) -> str:
    return _MOODLE_CODES.get(type(error).__name__, "moodle_error")


def _database_dropped(error: Exception) -> bool:
    try:
        import psycopg
    except ImportError:  # no driver: it cannot be the database
        return False
    return isinstance(error, psycopg.OperationalError)

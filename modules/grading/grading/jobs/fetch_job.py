"""The `fetch` job (FR-G-01; design §5.1, §5.2, §5.4; §13 row 15): read one course from Moodle and
store what a later step grades.

The rules of what a fetch takes are `grading.fetch`'s (merged in #397, #401, #403); this module only
stores their result:
* An assignment is stored only when a mentor has confirmed its `cmid` as a B1 assignment
  (`grading.assignment_key`; guide, #186). Moodle does not give the service account the
  assignment's idnumber, so without that row the tool cannot know which B1 assignment it is; the
  assignment is counted as not confirmed and nothing of it is read further.
* Its marking table is kept once per SHA-256 of its parsed form (`marking_table_snapshot`).
* Each submission the plan marks "to_grade" becomes one `submission_version`, keyed by
  `<attempt number>:<time modified>`; the same version fetched again is left as it is (a job may
  run more than once), and a resubmission is a new row. `moodle_snapshot` holds the Moodle fields
  that identify the attempt, its marking state and which parts were found: never submission text.
* Not yet: excerpts (their expiry needs GRADING_RETENTION_DAYS, design Q34), marking older
  versions stale (FR-G-08), and queuing the check and draft jobs that follow.

Moodle being unreachable, or the database dropping, asks for a retry; anything else Moodle refuses
fails the job with a stable code. One transaction per assignment.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
import uuid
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

from ..fetch import AssignmentPlan, file_reader, plan_fetch
from .queue import Database, Job, JobQueue, JobRequest, QueueSettings
from .runner import Failed, Handler, JobContext, Retry

# Proposed: well above a course of a few hundred submissions, each a few Moodle calls.
FETCH_MAX_RUN_S: Final = 600.0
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
) -> FetchSummary:
    """Read the course and store its confirmed assignments. `keep_going` is asked between
    assignments, so a job that lost its lease stops early."""
    course = find_course(client, course_id=course_id)
    if course is None:
        raise Failed("course_not_found")
    assignments = get_assignments(client, course.id)
    keys = _confirmed(database, site_id, course.id)
    first = plan_fetch(course, assignments, {})
    wanted = [a for a in first.assignments if a.status == "to_grade"]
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
        )
        stored, already = stored + new, already + old
    return FetchSummary(stored, already, sum(1 for a in wanted if a.cmid not in keys))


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
) -> tuple[int, int]:
    """(new versions, versions already stored) for one assignment, in one transaction."""
    table = assignment.marking_table
    if table is None:  # "to_grade" always has a table; a second check
        return 0, 0
    parsed = table_json(table)
    by_user = {s.user_id: s for s in submissions}
    new = old = 0
    with database.transaction():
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
    return new, old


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

"""The `write` job (FR-G-06; design §10.1; §13 row 23): write one version's approved grade to Moodle.

A write is made per submission version, never per criterion, and only when every criterion is
resolved: its latest approval event (the one no later event is based on) is `approve` or `edit`.
Then, in the order of design §10.1:
1. the grading-side preconditions: the version is not `stale`; it has a usable draft set; every
   criterion of its marking table is approved or edited; the table's total equals the assignment's
   maximum grade (`grade_scale_mismatch`); the grade is the sum of the approved scores;
2. a `write_attempt` row with status `intent`, the values to write and Moodle's snapshot. Its key is
   the version and the approval events written, so the same approval is never written twice;
3. one `write_draft_grade` call (`libs/moodle_ws`), which makes Moodle's own checks (locked states,
   marking workflow, existing grade, groups, comments, range: B4 R3, R9, R12 to R18), sends once with
   state `readyforrelease`, and reads the grade back;
4. the attempt ends `written` only when the library verified it; `unknown` when the answer was lost
   (the mentor decides: B4 R11, R14; LearnOps never writes again by itself); `mismatch` when the read-
   back differs; `refused` with the library's outcome as the reason otherwise.

Every step that ends an attempt is audited as `system:grading-write`. Nothing here releases a grade.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from audit_log import AuditEntry, record
from moodle_ws import (
    MoodleClient,
    MoodleError,
    MoodleTransport,
    get_assignments,
    load_site,
)
from moodle_ws.grade_write import COMMENT_PLUGIN_DATA, Outcome, read_write_context

from .queue import Database
from .runner import Failed, Handler, JobContext

ACTOR: Final = "system:grading-write"
# Proposed: a few Moodle reads, one write and a read-back.
WRITE_MAX_RUN_S: Final = 120.0
# An intent older than this was left by a worker that stopped: the runner ends a job after
# WRITE_MAX_RUN_S, so no live worker still holds it (design §5.3).
LOST_AFTER_S: Final = 2 * WRITE_MAX_RUN_S
# Moodle's plain-text format for the feedback comment (FORMAT_PLAIN).
PLAIN_FORMAT: Final = 2
# Library outcome -> the attempt's status and the version's state. Everything else is refused.
_ENDED: Final[Mapping[Outcome, tuple[str, str]]] = {
    Outcome.VERIFIED: ("written", "written"),
    Outcome.NEEDS_MENTOR_CONFIRMATION: ("unknown", "write_unknown"),
}


class NotWritable(Exception):
    """A grading-side precondition failed; nothing was recorded or sent. `code` says which."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Criterion:
    key: str  # its number in the marking table, from 1
    name: str
    points: int


@dataclass(frozen=True)
class Approved:
    """What a fully approved version writes."""

    version_id: uuid.UUID
    draft_set_id: uuid.UUID
    learner: int
    attempt: int
    cmid: int
    snapshot: Mapping[str, Any]
    criteria: tuple[Criterion, ...]
    scores: Mapping[str, Decimal]
    feedback: Mapping[str, str]
    events: tuple[uuid.UUID, ...]  # the head event of each criterion

    @property
    def total(self) -> Decimal:
        return sum(self.scores.values(), Decimal(0))

    @property
    def points(self) -> int:
        return sum(c.points for c in self.criteria)

    @property
    def key(self) -> str:
        """The idempotency key: the version and the events written (design §5.2)."""
        digest = hashlib.sha256(
            ",".join(sorted(map(str, self.events))).encode()
        ).hexdigest()
        return f"write:{self.version_id}:{digest[:32]}"

    def comment(self) -> str:
        """The text the mentor saw in the review preview: one block per criterion (design §9.5)."""
        blocks = []
        for c in self.criteria:
            score = self.scores[c.key]
            blocks.append(
                f"{c.name}: {_number(score)} / {c.points}\n{self.feedback[c.key]}".rstrip()
            )
        return "\n\n".join(blocks)


def _number(value: Decimal) -> str:
    return (
        format(value.normalize(), "f")
        if value != value.to_integral()
        else str(int(value))
    )


def approved_version(database: Database, version_id: uuid.UUID) -> Approved:
    """The version's approved grade, or `NotWritable` with the precondition that failed."""
    row = database.execute(
        "SELECT v.state, v.learner_ref, v.moodle_snapshot, s.parsed FROM grading.submission_version v "
        "JOIN grading.marking_table_snapshot s ON s.id = v.marking_table_snapshot_id WHERE v.id = %s",
        (version_id,),
    ).fetchone()
    if row is None:
        raise NotWritable("version_not_found")
    state, learner, snapshot, parsed = row
    if state == "stale":
        raise NotWritable("version_stale")
    drafts = database.execute(
        "SELECT id FROM grading.draft_set WHERE version_id = %s AND status = 'ok' "
        "ORDER BY created_at DESC LIMIT 1",
        (version_id,),
    ).fetchone()
    if drafts is None:
        raise NotWritable("no_draft")
    criteria = tuple(
        Criterion(str(i), str(c["name"]), int(c["points"]))
        for i, c in enumerate(parsed["criteria"], 1)
    )
    heads = _head_events(database, drafts[0])
    scores: dict[str, Decimal] = {}
    feedback: dict[str, str] = {}
    events = []
    for c in criteria:
        head = heads.get(c.key)
        if head is None or head[1] not in ("approve", "edit"):
            raise NotWritable("not_approved")
        event_id, _, after = head
        try:
            score = Decimal(str(after["score"]))
            if (
                not score.is_finite()
            ):  # NaN or infinity: no grade can be written from it
                raise ArithmeticError
        except (KeyError, TypeError, ArithmeticError):
            raise NotWritable("approval_without_score") from None
        scores[c.key] = score
        # A null feedback is no feedback, never the text "None".
        feedback[c.key] = str(after.get("feedback") or "")
        if not 0 <= scores[c.key] <= c.points:
            raise NotWritable("score_out_of_range")
        events.append(event_id)
    return Approved(
        version_id,
        drafts[0],
        int(learner),
        int(snapshot["attempt_number"]),
        int(snapshot["cmid"]),
        snapshot,
        criteria,
        scores,
        feedback,
        tuple(events),
    )


def _head_events(
    database: Database, draft_set_id: uuid.UUID
) -> dict[str, tuple[uuid.UUID, str, Mapping[str, Any]]]:
    """Per criterion, the event no later event is based on (design §5.3)."""
    rows = database.execute(
        "SELECT a.id, a.criterion_key, a.action, a.after FROM grading.approval a "
        "WHERE a.draft_set_id = %s AND NOT EXISTS (SELECT 1 FROM grading.approval b "
        "WHERE b.based_on_event_id = a.id)",
        (draft_set_id,),
    ).fetchall()
    heads: dict[str, tuple[uuid.UUID, str, Mapping[str, Any]]] = {}
    for event_id, key, action, after in rows:
        if key in heads:  # two heads for one criterion cannot be resolved: never guess
            raise NotWritable("approval_conflict")
        heads[key] = (event_id, action, after)
    return heads


def write_version(
    client: MoodleClient,
    database: Database,
    site_id: str,
    course_id: int,
    version_id: uuid.UUID,
) -> str:
    """Write one approved version and return the attempt's status (design §10.1)."""
    approved = approved_version(database, version_id)
    assignment = next(
        (a for a in get_assignments(client, course_id) if a.cmid == approved.cmid), None
    )
    if assignment is None:
        raise NotWritable("assignment_not_found")
    if approved.points != assignment.max_grade:
        raise NotWritable("grade_scale_mismatch")
    context = read_write_context(client, course_id, assignment.id)
    grade = float(approved.total)
    params = {
        "assignmentid": assignment.id,
        "userid": approved.learner,
        "grade": grade,
        "attemptnumber": approved.attempt,
        "addattempt": 0,
        "workflowstate": "readyforrelease",
        "applytoall": 0,
        "plugindata": {
            COMMENT_PLUGIN_DATA: {"text": approved.comment(), "format": PLAIN_FORMAT}
        },
    }
    intended = {
        "grade": _number(approved.total),
        "comment": approved.comment(),
        "state": "readyforrelease",
    }
    attempt, existing = _intent(database, approved, intended)
    if attempt is None:
        # This approval has an attempt already: it is never written twice (B4 R8, R11).
        earlier, status, age_s = existing
        if status != "intent":
            return "already_ended"
        if age_s <= LOST_AFTER_S:
            return "in_progress"  # another worker may be sending it right now
        # A worker stopped between recording the intent and ending it: the send may have happened,
        # so the mentor decides (design §5.3, B4 R11).
        return _end(
            database,
            approved,
            earlier,
            "unknown",
            "write_unknown",
            "worker_lost",
            site_id,
            course_id,
        )
    try:
        result = client.write_draft_grade(params, assignment.max_grade, context)
    except MoodleError as error:
        # The library returns every failure at or after the send as a result (write_sent,
        # uncertain); an error that escapes means it refused before sending: nothing reached Moodle.
        return _end(
            database,
            approved,
            attempt,
            "refused",
            "refused",
            _code(error),
            site_id,
            course_id,
        )
    if result.outcome in _ENDED:
        status, state = _ENDED[result.outcome]
        return _end(
            database,
            approved,
            attempt,
            status,
            state,
            None if status == "written" else result.outcome.value,
            site_id,
            course_id,
        )
    if result.outcome is Outcome.NOT_VERIFIED:
        if result.uncertain:
            return _end(
                database,
                approved,
                attempt,
                "unknown",
                "write_unknown",
                result.outcome.value,
                site_id,
                course_id,
            )
        return _end(
            database,
            approved,
            attempt,
            "mismatch",
            "conflict",
            result.outcome.value,
            site_id,
            course_id,
        )
    return _end(
        database,
        approved,
        attempt,
        "refused",
        "refused",
        result.outcome.value,
        site_id,
        course_id,
    )


def _code(error: Exception) -> str:
    """A library error's class as a stable code: GradeWriteNotAllowed -> grade_write_not_allowed."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", type(error).__name__).lower()[:64]


def _intent(
    database: Database, approved: Approved, intended: Mapping[str, Any]
) -> tuple[uuid.UUID | None, tuple[uuid.UUID, str, float]]:
    """The new attempt's id; or None and the existing attempt (id, status, age in seconds)."""
    with database.transaction():
        row = database.execute(
            "INSERT INTO grading.write_attempt (version_id, draft_set_id, idempotency_key, "
            "intended, moodle_snapshot) VALUES (%s, %s, %s, %s::jsonb, %s::jsonb) "
            "ON CONFLICT (idempotency_key) DO NOTHING RETURNING id",
            (
                approved.version_id,
                approved.draft_set_id,
                approved.key,
                json.dumps(intended),
                json.dumps(dict(approved.snapshot)),
            ),
        ).fetchone()
        if row is not None:
            database.execute(
                "UPDATE grading.submission_version SET state = 'write_queued' WHERE id = %s",
                (approved.version_id,),
            )
            return row[0], (row[0], "intent", 0.0)
        earlier = database.execute(
            "SELECT id, status, extract(epoch FROM now() - created_at) FROM grading.write_attempt "
            "WHERE idempotency_key = %s FOR UPDATE",
            (approved.key,),
        ).fetchone()
    return None, (earlier[0], str(earlier[1]), float(earlier[2]))


def _end(
    database: Database,
    approved: Approved,
    attempt: uuid.UUID,
    status: str,
    state: str,
    error_code: str | None,
    site_id: str,
    course_id: int,
) -> str:
    with database.transaction():
        ended = database.execute(
            "UPDATE grading.write_attempt SET status = %s, error_code = %s, finished_at = now() "
            "WHERE id = %s AND status = 'intent' RETURNING id",
            (status, error_code, attempt),
        ).fetchone()
        if ended is None:
            return "already_ended"  # another worker ended it first: its outcome stands
        database.execute(
            "UPDATE grading.submission_version SET state = %s WHERE id = %s",
            (state, approved.version_id),
        )
        ids: dict[str, str | int] = {
            "attempt": str(attempt),
            "version": str(approved.version_id),
            "site": site_id,
            "course": course_id,
        }
        if error_code:
            ids["error"] = error_code
        record(
            database,
            AuditEntry(
                module="grading",
                actor=ACTOR,
                action=f"write_attempt.{status}",
                object_ids=ids,
            ),
        )
    return status


def end_lost_writes(database: Database) -> int:
    """At the write worker's start: end every attempt a stopped worker left at `intent` as `unknown`
    (`worker_lost`; the mentor decides, B4 R11) and fail its write job, which the queue never
    reclaims. Returns how many attempts it ended."""
    with database.transaction():
        lost = database.execute(
            "UPDATE grading.write_attempt SET status = 'unknown', error_code = 'worker_lost', "
            "finished_at = now() WHERE status = 'intent' AND created_at < now() - "
            "make_interval(secs => %s) RETURNING id, version_id",
            (LOST_AFTER_S,),
        ).fetchall()
        for attempt, version in lost:
            database.execute(
                "UPDATE grading.submission_version SET state = 'write_unknown' WHERE id = %s "
                "AND state = 'write_queued'",
                (version,),
            )
            record(
                database,
                AuditEntry(
                    module="grading",
                    actor=ACTOR,
                    action="write_attempt.unknown",
                    object_ids={
                        "attempt": str(attempt),
                        "version": str(version),
                        "error": "worker_lost",
                    },
                ),
            )
        jobs = database.execute(
            "UPDATE grading.job SET status = 'failed', error_code = 'worker_lost', finished_at = now() "
            "WHERE type = 'write' AND status = 'running' AND lease_expires_at < now() RETURNING id",
        ).fetchall()
        for (job,) in jobs:
            record(
                database,
                AuditEntry(
                    module="grading",
                    actor=ACTOR,
                    action="job.failed",
                    object_ids={"job": str(job), "error": "worker_lost"},
                ),
            )
    return len(lost)


def write_handler(
    connect: Callable[[], Any],
    transport: Callable[[], MoodleTransport],
    environ: Mapping[str, str],
) -> Handler:
    """The runner's handler for `write` jobs. A write job runs once (the queue): a precondition that
    fails ends it failed with that code, and nothing is sent."""

    def handle(context: JobContext) -> None:
        job = context.job
        if job.version_id is None:
            raise Failed("bad_payload")
        try:
            client = MoodleClient(load_site(job.site_id, environ), transport())
        except MoodleError:
            raise Failed("moodle_site_not_configured") from None
        database = connect()
        try:
            write_version(
                client, database, job.site_id, job.moodle_course_id, job.version_id
            )
        except NotWritable as refused:
            raise Failed(refused.code) from None
        except MoodleError:
            # Before the intent row (reading the assignment or the write context): nothing was sent.
            raise Failed("moodle_unreachable") from None
        finally:
            close = getattr(database, "close", None)
            if close is not None:
                close()

    return handle

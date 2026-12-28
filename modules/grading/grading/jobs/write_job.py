"""The `write` job (FR-G-06; design §10.1; §13 row 23): write one version's approved grade to Moodle.

A write is made per submission version, never per criterion, and only when every criterion is
resolved: its latest approval event (the one no later event is based on) is `approve` or `edit`.
Then, in the order of design §10.1:
1. the preconditions, in `check_preconditions` (which `grading write --dry-run` and `--check` run
   too, so they never disagree with the write): the version is not `stale`; it has a usable draft
   set; every criterion of its marking table is approved or edited; the assignment is graded in
   points, its total equals the table's (`grade_scale_mismatch`), marking workflow is on and
   multiple marking is off (`markingallocation` 0); and Moodle's submission still has the attempt,
   time modified and status of the fetch (precondition 2; otherwise the version becomes `stale`);
2. a `write_attempt` row with status `intent`, the values to write, Moodle's snapshot and the grade
   and state before (`previous_state`, for the mentor's undo by hand). Its key is the version and
   the approval events written, so the same approval is never written twice;
3. one `write_draft_grade` call (`libs/moodle_ws`), which makes Moodle's own checks (locked states,
   marking workflow, existing grade, groups, comments, range: B4 R3, R9, R12 to R18), sends once with
   state `readyforrelease`, and reads the grade back;
4. the attempt ends `written` only when the library verified it; `unknown` when the answer was lost
   (the mentor decides: B4 R11, R14; LearnOps never writes again by itself); `mismatch` when the read-
   back differs; `refused` with the library's outcome as the reason otherwise.

Every step that ends an attempt is audited as `system:grading-write`. Nothing here releases a grade.

A handler the runner gave up on keeps running (a thread cannot be stopped), so the send is gated
(review on #468): right before `mod_assign_save_grade` the transport checks that the job's lease is
held and that the attempt is still `intent` and younger than `SEND_WINDOW_S` (database time).
Recovery calls an `intent` abandoned only after `lost_after_s`: the window plus the longest one Moodle
call can take. So no send can still be under way when an attempt is marked `unknown`.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, ClassVar, Final

from audit_log import AuditEntry, record
from moodle_ws import (
    Assignment,
    GradeBefore,
    MoodleClient,
    MoodleError,
    MoodleTransport,
    get_assignments,
    get_submissions,
    load_site,
    read_grade_before,
)
from moodle_ws.allowlist import load_allowlist
from moodle_ws.client import SAVE_GRADE
from moodle_ws.config import SiteSettings
from moodle_ws.grade_write import (
    COMMENT_PLUGIN_DATA,
    Outcome,
    WriteContext,
    read_write_context,
)
from moodle_ws.http_transport import TransportLimits, load_limits

from .. import messages
from .queue import Database, Job, still_held
from .runner import Failed, Handler, JobContext

ACTOR: Final = "system:grading-write"
# Proposed: a few Moodle reads, one write and a read-back.
WRITE_MAX_RUN_S: Final = 120.0
# The send may start only this long after the intent was recorded (database time; the gate below).
SEND_WINDOW_S: Final = WRITE_MAX_RUN_S
SWEEP_MARGIN_S: Final = 60.0


def lost_after_s(limits: TransportLimits) -> float:
    """How old an `intent` must be before recovery may call it abandoned (review on #468).

    A send starts only inside SEND_WINDOW_S of the intent, and one Moodle call ends within the
    transport's overall deadline plus one socket timeout (the deadline is checked between reads).
    Past this, no handler, not even one the runner gave up on, can still be sending."""
    return SEND_WINDOW_S + limits.deadline_s + limits.timeout_s + SWEEP_MARGIN_S


# With the transport's default limits; the worker uses its own (MOODLE_WS_TIMEOUT_S, ..._DEADLINE_S).
LOST_AFTER_S: Final = lost_after_s(TransportLimits())
# Moodle's plain-text format for the feedback comment (FORMAT_PLAIN).
PLAIN_FORMAT: Final = 2
# Library outcome -> the attempt's status and the version's state. Everything else is refused.
_ENDED: Final[Mapping[Outcome, tuple[str, str]]] = {
    Outcome.VERIFIED: ("written", "written"),
    Outcome.NEEDS_MENTOR_CONFIRMATION: ("unknown", "write_unknown"),
}


class SendStopped(MoodleError):
    """The gate's refusal, raised in place of the send: nothing reached Moodle. The library keeps
    the class and re-raises it as a pre-send refusal, so the attempt ends `refused` (`send_stopped`)."""

    code: ClassVar[str] = "send_stopped"


class SendGate:
    """Opened by `write_version` once the attempt's intent is recorded; checked right before the send."""

    def __init__(
        self, database: Database, lease_lost: threading.Event, claim: Job
    ) -> None:
        self.database, self.lease_lost, self.claim = database, lease_lost, claim
        self.attempt: uuid.UUID | None = None

    def check(self) -> None:
        if self.lease_lost.is_set() or self.attempt is None:
            raise SendStopped(messages.WRITE_SEND_STOPPED)
        # The database's lease, not only the keeper's event, which is set late (review on #468).
        if not still_held(self.database, self.claim):
            raise SendStopped(messages.WRITE_SEND_STOPPED)
        still_open = self.database.execute(
            "SELECT 1 FROM grading.write_attempt WHERE id = %s AND status = 'intent' "
            "AND created_at > now() - make_interval(secs => %s)",
            (self.attempt, SEND_WINDOW_S),
        ).fetchone()
        if still_open is None:
            raise SendStopped(messages.WRITE_SEND_STOPPED)


class GatedTransport:
    """A transport that asks the gate before `mod_assign_save_grade`; every other call passes."""

    def __init__(self, inner: MoodleTransport, gate: SendGate) -> None:
        self._inner, self._gate = inner, gate
        self._allowlist = load_allowlist()

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        if function == self._allowlist.resolve(SAVE_GRADE, settings.moodle_version):
            self._gate.check()
        return self._inner.call(settings, function, params)


class NotWritable(Exception):
    """A precondition failed; nothing was recorded or sent. `code` says which."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SubmissionChanged(NotWritable):
    """Precondition 2: Moodle's submission is not the one fetched. The write marks the version
    `stale` (design §5.4); a dry run only reports it."""

    def __init__(self) -> None:
        super().__init__("submission_changed")


# The fields that identify a submission version (design §5.4; B4 §5 check 3), as the fetch stores them.
IDENTIFYING: Final = ("attempt_number", "time_modified", "status")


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
        """The text the mentor saw in the review preview (design §9.5)."""
        return comment_text(self.criteria, self.scores, self.feedback)


RETRY_MARK: Final = ":r"


def attempt_key(base: str, retry: int) -> str:
    """The attempt's idempotency key: the approval's key, plus `:r<n>` for the n-th retry a mentor asked
    for (design §6.1 retry route, §10.1). A retry is a new attempt that runs every precondition again."""
    return base if retry == 0 else f"{base}{RETRY_MARK}{retry}"


def base_key(key: str) -> str:
    """The approval's key an attempt key was made from (the key itself has no `:r`)."""
    return key.partition(RETRY_MARK)[0]


def comment_text(
    criteria: Sequence[Criterion],
    scores: Mapping[str, Decimal],
    feedback: Mapping[str, str],
) -> str:
    """The feedback comment, one block per criterion. The review preview calls this too, so the
    mentor sees exactly the text that is written (design §6.1, §9.5)."""
    blocks = []
    for c in criteria:
        blocks.append(
            f"{c.name}: {_number(scores[c.key])} / {c.points}\n{feedback[c.key]}".rstrip()
        )
    return "\n\n".join(blocks)


def grade_text(value: Decimal) -> str:
    """A grade as the mentor reads it: 7.5, 8 (no trailing zeros)."""
    return _number(value)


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


@dataclass(frozen=True)
class Plan:
    """What one write would send, after every precondition passed."""

    approved: Approved
    assignment: Assignment
    context: WriteContext
    before: GradeBefore


def check_preconditions(
    client: MoodleClient, database: Database, course_id: int, version_id: uuid.UUID
) -> Plan:
    """Every precondition of design §10.1 that is checked before the intent; reads only. Raises
    NotWritable with the first that fails. The library checks the rest when it writes (B4)."""
    approved = approved_version(database, version_id)
    assignment = next(
        (a for a in get_assignments(client, course_id) if a.cmid == approved.cmid), None
    )
    if assignment is None:
        raise NotWritable("assignment_not_found")
    if assignment.grading_type != "points":  # precondition 5
        raise NotWritable("not_graded_in_points")
    if approved.points != assignment.max_grade:
        raise NotWritable("grade_scale_mismatch")
    if not assignment.marking_workflow:  # precondition 3 (B4 R13)
        raise NotWritable("marking_workflow_off")
    if assignment.marking_allocation != 0:  # precondition 12: absent or 1 is refused
        raise NotWritable("multiple_marking")
    _same_submission(client, assignment.id, approved)
    context = read_write_context(client, course_id, assignment.id)
    before = read_grade_before(client, assignment.id, approved.learner)
    return Plan(approved, assignment, context, before)


def _same_submission(
    client: MoodleClient, assignment_id: int, approved: Approved
) -> None:
    """Precondition 2: the learner's row in Moodle has the identifying fields of the fetch."""
    if any(field not in approved.snapshot for field in IDENTIFYING):
        raise NotWritable("snapshot_incomplete")  # design §5.4: then writing is blocked
    rows = [
        row
        for row in get_submissions(client, [assignment_id])[assignment_id]
        if row.user_id == approved.learner
    ]
    if len(rows) != 1:
        raise SubmissionChanged()
    now = {
        "attempt_number": rows[0].attempt_number,
        "time_modified": rows[0].time_modified,
        "status": rows[0].status,
    }
    if any(now[field] != approved.snapshot[field] for field in IDENTIFYING):
        raise SubmissionChanged()


def _mark_stale(database: Database, version_id: uuid.UUID) -> None:
    with database.transaction():
        database.execute(
            "UPDATE grading.submission_version SET state = 'stale' WHERE id = %s",
            (version_id,),
        )


def write_version(
    client: MoodleClient,
    database: Database,
    site_id: str,
    course_id: int,
    version_id: uuid.UUID,
    *,
    gate: SendGate | None = None,
    lost_after: float = LOST_AFTER_S,
    retry: int = 0,
) -> str:
    """Write one approved version and return the attempt's status (design §10.1).

    `gate` is the one `client`'s transport asks before the send (`write_handler` wires both).
    `retry` is the n-th retry a mentor asked for: a new attempt with its own key, same checks."""
    try:
        plan = check_preconditions(client, database, course_id, version_id)
    except SubmissionChanged:
        _mark_stale(
            database, version_id
        )  # a stale version is never written (design §5.4)
        raise
    approved, assignment, context = plan.approved, plan.assignment, plan.context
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
    if gate is not None and gate.lease_lost.is_set():
        raise NotWritable(
            "lease_lost"
        )  # the runner gave up on this job: record nothing
    key = attempt_key(approved.key, retry)
    attempt, existing = _intent(
        database, approved, intended, _previous(plan.before), key
    )
    if attempt is not None and gate is not None:
        gate.attempt = attempt
    if attempt is None:
        # This approval has an attempt already: it is never written twice (B4 R8, R11).
        earlier, status, age_s = existing
        if status != "intent":
            return "already_ended"
        if age_s <= lost_after:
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


def _previous(before: GradeBefore) -> dict[str, Any]:
    """`write_attempt.previous_state`: what the mentor restores by hand to undo (design §10.1)."""
    return {
        "grade": before.grade,
        "grade_read": before.grade_read,
        "state": before.state,
        "feedback": "not_readable",  # no B4 function returns it before release (lab check 6)
    }


def _intent(
    database: Database,
    approved: Approved,
    intended: Mapping[str, Any],
    previous: Mapping[str, Any] | None = None,
    key: str | None = None,
) -> tuple[uuid.UUID | None, tuple[uuid.UUID, str, float]]:
    """The new attempt's id; or None and the existing attempt (id, status, age in seconds)."""
    key = approved.key if key is None else key
    with database.transaction():
        row = database.execute(
            "INSERT INTO grading.write_attempt (version_id, draft_set_id, idempotency_key, "
            "intended, moodle_snapshot, previous_state) VALUES (%s, %s, %s, %s::jsonb, "
            "%s::jsonb, %s::jsonb) ON CONFLICT (idempotency_key) DO NOTHING RETURNING id",
            (
                approved.version_id,
                approved.draft_set_id,
                key,
                json.dumps(intended),
                json.dumps(dict(approved.snapshot)),
                None if previous is None else json.dumps(dict(previous)),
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
            (key,),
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


def end_lost_writes(database: Database, lost_after: float = LOST_AFTER_S) -> int:
    """At the write worker's start: end every attempt a stopped worker left at `intent` as `unknown`
    (`worker_lost`; the mentor decides, B4 R11) and fail its write job, which the queue never
    reclaims. Returns how many attempts it ended."""
    with database.transaction():
        lost = database.execute(
            "UPDATE grading.write_attempt SET status = 'unknown', error_code = 'worker_lost', "
            "finished_at = now() WHERE status = 'intent' AND created_at < now() - "
            "make_interval(secs => %s) RETURNING id, version_id",
            (lost_after,),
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
        retry = job.payload.get("retry", 0)
        if job.version_id is None or type(retry) is not int or retry < 0:
            raise Failed("bad_payload")
        try:
            site = load_site(job.site_id, environ)
            lost_after = lost_after_s(load_limits(environ))
        except MoodleError:
            raise Failed("moodle_site_not_configured") from None
        database = connect()
        try:
            gate = SendGate(database, context.lease_lost, job)
            client = MoodleClient(site, GatedTransport(transport(), gate))
            # The status is not used: every outcome, `in_progress` included, ends this job as done.
            # A write job is never retried, and `in_progress` means another worker holds the attempt
            # and ends it itself; recovery ends it if that worker stops (review on #468).
            write_version(
                client,
                database,
                job.site_id,
                job.moodle_course_id,
                job.version_id,
                gate=gate,
                lost_after=lost_after,
                retry=retry,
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

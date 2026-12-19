"""The write job on PostgreSQL 16 (FR-G-06; design §10.1; B4 R8, R11, R14; §13 row 23).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Moodle is a fake client: the Moodle-side checks and the read-back are the library's own
(`libs/moodle_ws`, lab-verified in L4); here the fake returns each of its outcomes. Test data only.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_fetch_cli import ENV

from grading.jobs import write_job
from grading.jobs.runner import Failed, JobContext
from grading.jobs.queue import Job
from moodle_ws import GradeBefore, GradeWriteNotAllowed, MoodleUnreachable
from moodle_ws.grade_write import Outcome, WriteContext, WriteResult

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
TABLE = {
    "points_total": 10,
    "criteria": [
        {
            "name": "Working demo",
            "points": 6,
            "full_marks_when": "It opens.",
            "checks": [],
        },
        {
            "name": "Report",
            "points": 4,
            "full_marks_when": "Two choices.",
            "checks": [],
        },
    ],
}

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def _migrations() -> list[Any]:
    from db_migrate.discovery import discover

    found = discover(ROOT)
    return [m for m in found if m.area == "shared"] + [
        m for m in found if m.area == "grading"
    ]


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    yield from migrated()


def migrated() -> Iterator[Any]:
    """A connection to the migrated throwaway database, reverted after (shared by the write tests)."""
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute(
            "CREATE SCHEMA shared"
        )  # the migration runner makes it, not a migration
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


class Assignment:
    def __init__(self, max_grade: int = 10) -> None:
        self.id, self.cmid, self.max_grade = 32, 84, max_grade
        self.grading_type, self.marking_workflow, self.marking_allocation = (
            "points",
            True,
            0,
        )


class Row:
    """The learner's submission row as Moodle shows it now (precondition 2)."""

    def __init__(self, user_id: int = 21, attempt_number: int = 0,
                 time_modified: int = 1796000000, status: str = "submitted") -> None:  # fmt: skip
        self.user_id, self.attempt_number = user_id, attempt_number
        self.time_modified, self.status = time_modified, status


class Moodle:
    """A client whose one write returns `outcome`, or raises `failure`."""

    def __init__(self, outcome: Outcome = Outcome.VERIFIED, *, uncertain: bool = False,
                 failure: Exception | None = None) -> None:  # fmt: skip
        self.outcome, self.uncertain, self.failure = outcome, uncertain, failure
        self.writes: list[dict[str, Any]] = []

    def call(self, settings: Any, function: str, params: Any) -> Any:
        raise AssertionError(f"no Moodle call expected here: {function}")

    def write_draft_grade(
        self, params: Any, max_grade: object, context: Any
    ) -> WriteResult:
        self.writes.append({"params": params, "max_grade": max_grade})
        if self.failure is not None:
            raise self.failure
        return WriteResult(
            self.outcome, "fake", write_sent=True, uncertain=self.uncertain
        )


SUBMISSIONS: list[Row] = []
BEFORE = GradeBefore(None, True, "inmarking")


@pytest.fixture
def fake_reads(monkeypatch: pytest.MonkeyPatch) -> list[Assignment]:
    return install_fake_reads(monkeypatch)


def install_fake_reads(monkeypatch: pytest.MonkeyPatch) -> list[Assignment]:
    """Moodle's reads for a writable version (shared by the write tests)."""
    assignments = [Assignment()]
    SUBMISSIONS[:] = [Row()]
    monkeypatch.setattr(
        write_job, "get_assignments", lambda client, course: assignments
    )
    monkeypatch.setattr(
        write_job, "get_submissions", lambda client, ids: {ids[0]: list(SUBMISSIONS)}
    )
    monkeypatch.setattr(
        write_job, "read_grade_before", lambda client, assignment, learner: BEFORE
    )
    monkeypatch.setattr(
        write_job,
        "read_write_context",
        lambda client, course, assignment: WriteContext(
            course_id=course,
            assignment_id=assignment,
            comments_enabled=True,
            separate_groups=False,
        ),
    )
    return assignments


def make_version(db: Any, state: str = "approved") -> uuid.UUID:
    snapshot = db.execute(
        "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, assignment_idnumber, "
        "table_hash, parsed) VALUES ('moodle53', 6, 'week-2', %s, %s::jsonb) RETURNING id",
        (uuid.uuid4().hex * 2, json.dumps(TABLE)),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id, state) VALUES "
        "('moodle53', 6, 'week-2', 21, %s, %s::jsonb, %s, %s) RETURNING id",
        (
            f"0:{uuid.uuid4().int % 10**9}",
            json.dumps(
                {
                    "attempt_number": 0,
                    "time_modified": 1796000000,
                    "status": "submitted",
                    "grading_status": "notmarked",
                    "cmid": 84,
                }
            ),
            snapshot,
            state,
        ),
    ).fetchone()[0]


def make_drafts(db: Any, version: uuid.UUID) -> uuid.UUID:
    drafts = db.execute(
        "INSERT INTO grading.draft_set (version_id, prompt_version, status) "
        "VALUES (%s, 'grade_draft@1', 'ok') RETURNING id",
        (version,),
    ).fetchone()[0]
    for key, score in (("1", 5), ("2", 3)):
        db.execute(
            "INSERT INTO grading.draft (draft_set_id, criterion_key, score, evidence, status) "
            "VALUES (%s, %s, %s, %s::jsonb, 'ok')",
            (drafts, key, score, json.dumps([{"kind": "check", "id": f"{key}.1"}])),
        )
    return drafts


def decide(db: Any, version: uuid.UUID, drafts: uuid.UUID, key: str, action: str,
           score: int | None, based_on: uuid.UUID | None = None) -> uuid.UUID:  # fmt: skip
    after = (
        {} if score is None else {"score": score, "feedback": f"Feedback for {key}."}
    )
    return db.execute(
        "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
        "based_on_event_id, approver_sub, before, after) VALUES (%s, %s, %s, %s, %s, "
        "'mentor-sub-1', '{}'::jsonb, %s::jsonb) RETURNING id",
        (version, drafts, key, action, based_on, json.dumps(after)),
    ).fetchone()[0]


def approved(db: Any) -> uuid.UUID:
    version = make_version(db)
    drafts = make_drafts(db, version)
    decide(db, version, drafts, "1", "approve", 5)
    decide(db, version, drafts, "2", "edit", 4)
    return version


def write(db: Any, version: uuid.UUID, moodle: Moodle) -> str:
    return write_job.write_version(moodle, db, "moodle53", 6, version)  # type: ignore[arg-type]


def attempt(db: Any, version: uuid.UUID) -> tuple[Any, ...]:
    return db.execute(
        "SELECT status, error_code, finished_at IS NOT NULL, intended FROM grading.write_attempt "
        "WHERE version_id = %s",
        (version,),
    ).fetchone()


def state(db: Any, version: uuid.UUID) -> str:
    return str(
        db.execute(
            "SELECT state FROM grading.submission_version WHERE id = %s", (version,)
        ).fetchone()[0]
    )


# --- a fully approved version is written once (design §10.1) ------------------------------------


def test_an_approved_version_is_written_with_the_sum_and_the_previewed_text(
    database: Any, fake_reads: Any
) -> None:
    version = approved(database)
    moodle = Moodle()
    assert write(database, version, moodle) == "written"
    ((sent,),) = [(w["params"],) for w in moodle.writes]
    assert sent["grade"] == 9.0 and sent["attemptnumber"] == 0 and sent["userid"] == 21
    assert (
        sent["workflowstate"] == "readyforrelease"
    )  # never released (CLAUDE.md rule 5)
    assert (sent["addattempt"], sent["applytoall"]) == (0, 0)
    comment = sent["plugindata"]["assignfeedbackcomments_editor"]["text"]
    assert (
        comment
        == "Working demo: 5 / 6\nFeedback for 1.\n\nReport: 4 / 4\nFeedback for 2."
    )
    status, error, finished, intended = attempt(database, version)
    assert (status, error, finished) == ("written", None, True)
    assert intended == {"grade": "9", "comment": comment, "state": "readyforrelease"}
    assert state(database, version) == "written"
    audit = database.execute(
        "SELECT actor, action FROM shared.audit_log WHERE object_ids->>'version' = %s",
        (str(version),),
    ).fetchall()
    assert audit == [("system:grading-write", "write_attempt.written")]


def test_the_same_approval_is_never_written_twice(
    database: Any, fake_reads: Any
) -> None:
    version = approved(database)
    write(database, version, Moodle())
    second = Moodle()
    assert write(database, version, second) == "already_ended"
    assert second.writes == []  # B4 R8, R11


@pytest.mark.parametrize(
    ("moodle", "status", "version_state", "error"),
    [
        (
            Moodle(Outcome.NEEDS_MENTOR_CONFIRMATION),
            "unknown",
            "write_unknown",
            "needs_mentor_confirmation",
        ),
        (
            Moodle(Outcome.NOT_VERIFIED, uncertain=True),
            "unknown",
            "write_unknown",
            "not_verified",
        ),
        (Moodle(Outcome.NOT_VERIFIED), "mismatch", "conflict", "not_verified"),
        (Moodle(Outcome.REFUSED_LOCKED), "refused", "refused", "refused_locked"),
        (
            Moodle(Outcome.REFUSED_ALREADY_GRADED),
            "refused",
            "refused",
            "refused_already_graded",
        ),
        (
            Moodle(failure=GradeWriteNotAllowed("x")),
            "refused",
            "refused",
            "grade_write_not_allowed",
        ),
        (
            Moodle(failure=MoodleUnreachable("x")),
            "refused",
            "refused",
            "moodle_unreachable",
        ),
    ],
    ids=[
        "mentor confirms",
        "lost answer",
        "read-back differs",
        "locked",
        "already graded",
        "library refused before the send",
        "library error before the send",
    ],
)
def test_each_outcome_ends_the_attempt_and_never_retries(
    database: Any,
    fake_reads: Any,
    moodle: Moodle,
    status: str,
    version_state: str,
    error: str,
) -> None:
    version = approved(database)
    assert write(database, version, moodle) == status
    assert attempt(database, version)[:3] == (status, error, True)
    assert state(database, version) == version_state
    assert len(moodle.writes) == 1


# --- nothing is sent unless every grading-side precondition holds -------------------------------


def test_a_criterion_not_yet_approved_blocks_the_write(
    database: Any, fake_reads: Any
) -> None:
    version = make_version(database)
    drafts = make_drafts(database, version)
    decide(database, version, drafts, "1", "approve", 5)  # criterion 2 has no decision
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert raised.value.code == "not_approved"
    assert attempt(database, version) is None


def test_a_rejected_or_revoked_criterion_blocks_the_write(
    database: Any, fake_reads: Any
) -> None:
    version = make_version(database)
    drafts = make_drafts(database, version)
    decide(database, version, drafts, "1", "approve", 5)
    first = decide(database, version, drafts, "2", "approve", 3)
    decide(database, version, drafts, "2", "revoke", None, based_on=first)
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert raised.value.code == "not_approved"


def test_the_latest_event_wins(database: Any, fake_reads: Any) -> None:
    version = make_version(database)
    drafts = make_drafts(database, version)
    decide(database, version, drafts, "1", "approve", 5)
    first = decide(database, version, drafts, "2", "approve", 3)
    decide(database, version, drafts, "2", "edit", 2, based_on=first)
    moodle = Moodle()
    write(database, version, moodle)
    assert moodle.writes[0]["params"]["grade"] == 7.0


def test_a_stale_version_is_never_written(database: Any, fake_reads: Any) -> None:
    version = approved(database)
    database.execute(
        "UPDATE grading.submission_version SET state = 'stale' WHERE id = %s",
        (version,),
    )
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert raised.value.code == "version_stale"


def test_a_table_total_that_is_not_the_maximum_grade_is_refused(
    database: Any, fake_reads: Any
) -> None:
    fake_reads[0].max_grade = 20
    version = approved(database)
    moodle = Moodle()
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, moodle)
    assert raised.value.code == "grade_scale_mismatch"
    assert moodle.writes == [] and attempt(database, version) is None


def test_an_approved_score_above_the_criterions_points_is_refused(
    database: Any, fake_reads: Any
) -> None:
    version = make_version(database)
    drafts = make_drafts(database, version)
    decide(database, version, drafts, "1", "approve", 7)  # criterion 1 has 6 points
    decide(database, version, drafts, "2", "approve", 3)
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert raised.value.code == "score_out_of_range"


def test_the_handler_fails_the_job_with_the_precondition(
    database: Any, fake_reads: Any
) -> None:
    import threading

    version = make_version(database)
    make_drafts(database, version)
    job = Job(
        uuid.uuid4(),
        uuid.uuid4(),
        "write",
        "moodle53",
        6,
        version,
        {},
        "running",
        1,
        1,
        "w",
        None,
    )
    handler = write_job.write_handler(
        lambda: psycopg.connect(URL, autocommit=True),  # type: ignore[union-attr]
        lambda: Moodle(),  # type: ignore[arg-type, return-value]
        ENV,
    )
    with pytest.raises(Failed) as raised:
        handler(JobContext(job, threading.Event()))
    assert raised.value.code == "not_approved"


# --- an attempt a stopped worker left open (review on #468, point 1) -----------------------------


def left_open(db: Any, version: uuid.UUID, age_s: int) -> None:
    """The intent of a first run whose worker stopped before ending it."""
    write_job._intent(  # noqa: SLF001 - the first half of a run, as a stopped worker leaves it
        db, write_job.approved_version(db, version), {"grade": "9"}
    )
    db.execute(
        "UPDATE grading.write_attempt SET created_at = now() - make_interval(secs => %s) "
        "WHERE version_id = %s",
        (age_s, version),
    )


def test_an_old_open_attempt_becomes_unknown_and_nothing_is_sent_again(
    database: Any, fake_reads: Any
) -> None:
    version = approved(database)
    left_open(database, version, 3600)
    moodle = Moodle()
    assert write(database, version, moodle) == "unknown"
    assert (
        moodle.writes == []
    )  # the mentor decides; LearnOps never writes again by itself
    assert attempt(database, version)[:3] == ("unknown", "worker_lost", True)
    assert state(database, version) == "write_unknown"
    assert write(database, version, Moodle()) == "already_ended"


def test_a_recent_open_attempt_is_left_to_the_worker_that_may_be_sending_it(
    database: Any, fake_reads: Any
) -> None:
    version = approved(database)
    left_open(database, version, 5)
    moodle = Moodle()
    assert write(database, version, moodle) == "in_progress"
    assert moodle.writes == [] and attempt(database, version)[0] == "intent"


def test_the_worker_start_ends_lost_attempts_and_fails_their_jobs(
    database: Any, fake_reads: Any
) -> None:
    from grading.jobs.queue import JobQueue, JobRequest, QueueSettings

    old, recent = approved(database), approved(database)
    left_open(database, old, 3600)
    left_open(database, recent, 5)
    job = JobQueue(database, QueueSettings()).enqueue(
        JobRequest(
            uuid.uuid4(), "write", "moodle53", 6, f"write:{old}:lost", version_id=old
        )
    )
    database.execute(
        "UPDATE grading.job SET status = 'running', attempts = 1, lease_owner = 'write@w#1', "
        "lease_expires_at = now() - interval '1 minute', started_at = now() - interval '1 hour' "
        "WHERE id = %s",
        (job.id,),
    )
    assert write_job.end_lost_writes(database) >= 1
    assert attempt(database, old)[:2] == ("unknown", "worker_lost")
    assert attempt(database, recent)[0] == "intent"
    assert state(database, old) == "write_unknown"
    assert database.execute(
        "SELECT status, error_code FROM grading.job WHERE id = %s", (job.id,)
    ).fetchone() == ("failed", "worker_lost")


# --- a handler the runner gave up on never sends (review on #468, vnaags) -----------------------


class Scripted:
    """Moodle behind the real library: the reads before the send answer as a writable, ungraded
    attempt, and `before_send` runs between them and the send (after the intent is recorded)."""

    def __init__(self, before_send: Any = None) -> None:
        self.before_send, self.functions = before_send, []

    def call(self, settings: Any, function: str, params: Any) -> Any:
        self.functions.append(function)
        if function == "mod_assign_get_submission_status":
            return {
                "lastattempt": {
                    "gradingstatus": "notmarked",
                    "submission": {"attemptnumber": 0},
                }
            }
        if function == "mod_assign_get_grades":
            if (
                self.before_send is not None
                and "mod_assign_save_grade" not in self.functions
            ):
                self.before_send()
            return {"assignments": [], "warnings": []}
        if function == "mod_assign_save_grade":
            return None
        raise AssertionError(f"unexpected Moodle call: {function}")


def claimed(db: Any, version: uuid.UUID) -> Job:
    """The version's write job as this worker claimed it: running, its lease a minute ahead."""
    from grading.jobs.queue import JobQueue, JobRequest, QueueSettings

    db.execute("DELETE FROM grading.job WHERE type = 'write'")
    job = JobQueue(db, QueueSettings()).enqueue(
        JobRequest(
            uuid.uuid4(),
            "write",
            "moodle53",
            6,
            f"write:{version}:g",
            version_id=version,
        )
    )
    row = db.execute(
        "UPDATE grading.job SET status = 'running', attempts = 1, lease_owner = 'write@g#1', "
        "lease_expires_at = now() + interval '1 minute', started_at = now() WHERE id = %s "
        "RETURNING id, run_id, type, site_id, moodle_course_id, version_id, payload, status, "
        "attempts, max_attempts, lease_owner, error_code",
        (job.id,),
    ).fetchone()
    return Job(*row)


def gated_write(
    db: Any, version: uuid.UUID, moodle: Scripted, lost: Any, claim: Job | None = None
) -> str:
    from moodle_ws import MoodleClient, load_site

    gate = write_job.SendGate(db, lost, claim or claimed(db, version))
    client = MoodleClient(
        load_site("moodle53", ENV), write_job.GatedTransport(moodle, gate)
    )
    return write_job.write_version(client, db, "moodle53", 6, version, gate=gate)


def test_an_open_gate_lets_the_one_send_through(database: Any, fake_reads: Any) -> None:
    import threading

    version, moodle = approved(database), Scripted()
    gated_write(database, version, moodle, threading.Event())
    assert moodle.functions.count("mod_assign_save_grade") == 1


def test_a_lease_lost_after_the_intent_stops_the_send(
    database: Any, fake_reads: Any
) -> None:
    import threading

    version, lost = approved(database), threading.Event()
    moodle = Scripted(
        before_send=lost.set
    )  # the runner gives up while Moodle is being read
    assert gated_write(database, version, moodle, lost) == "refused"
    assert "mod_assign_save_grade" not in moodle.functions
    assert attempt(database, version)[:2] == ("refused", "send_stopped")
    assert state(database, version) == "refused"


# vnaags on #468: the database's lease is checked at the send, not only the keeper's event, which
# is set only after a renewal fails. Each fencing condition, broken while Moodle is read.
@pytest.mark.parametrize(
    "broken",
    [
        "lease_expires_at = now() - interval '1 second'",  # the lease ran out
        "lease_owner = 'write@other#1'",  # another worker holds it
        "attempts = 0",  # not this claim's attempt (a write never has a second, job_write_single_attempt)
        # no longer running: cancelled, with the ending fields the table requires
        "status = 'cancelled', lease_owner = NULL, lease_expires_at = NULL, finished_at = now()",
    ],
)
def test_a_lease_the_database_no_longer_holds_stops_the_send(
    database: Any, fake_reads: Any, broken: str
) -> None:
    import threading

    version = approved(database)
    claim, lost = (
        claimed(database, version),
        threading.Event(),
    )  # the event is never set

    def expire() -> None:
        database.execute(f"UPDATE grading.job SET {broken} WHERE id = %s", (claim.id,))

    moodle = Scripted(before_send=expire)
    assert gated_write(database, version, moodle, lost, claim) == "refused"
    assert not lost.is_set()
    assert "mod_assign_save_grade" not in moodle.functions
    assert attempt(database, version)[:2] == ("refused", "send_stopped")


def test_an_intent_older_than_the_send_window_is_never_sent(
    database: Any, fake_reads: Any
) -> None:
    import threading

    version = approved(database)

    def age() -> None:
        database.execute(
            "UPDATE grading.write_attempt SET created_at = now() - make_interval(secs => %s) "
            "WHERE version_id = %s",
            (write_job.SEND_WINDOW_S + 1, version),
        )

    moodle = Scripted(before_send=age)
    assert gated_write(database, version, moodle, threading.Event()) == "refused"
    assert "mod_assign_save_grade" not in moodle.functions
    assert attempt(database, version)[:2] == ("refused", "send_stopped")


def test_an_attempt_recovery_ended_is_never_sent_and_keeps_its_outcome(
    database: Any, fake_reads: Any
) -> None:
    import threading

    version = approved(database)

    def recovered() -> None:
        database.execute(
            "UPDATE grading.write_attempt SET status = 'unknown', error_code = 'worker_lost', "
            "finished_at = now() WHERE version_id = %s",
            (version,),
        )

    moodle = Scripted(before_send=recovered)
    assert gated_write(database, version, moodle, threading.Event()) == "already_ended"
    assert "mod_assign_save_grade" not in moodle.functions
    assert attempt(database, version)[:2] == ("unknown", "worker_lost")


def test_a_lease_lost_before_the_intent_records_nothing(
    database: Any, fake_reads: Any
) -> None:
    import threading

    version, lost = approved(database), threading.Event()
    lost.set()
    with pytest.raises(write_job.NotWritable) as raised:
        gated_write(database, version, Scripted(), lost)
    assert raised.value.code == "lease_lost"
    assert database.execute(
        "SELECT count(*) FROM grading.write_attempt WHERE version_id = %s", (version,)
    ).fetchone() == (0,)


def test_recovery_waits_past_the_send_window_and_the_longest_moodle_call() -> None:
    from moodle_ws.http_transport import TransportLimits

    for limits in (TransportLimits(), TransportLimits(timeout_s=90, deadline_s=600)):
        wait = write_job.lost_after_s(limits)
        assert wait > write_job.SEND_WINDOW_S + limits.deadline_s + limits.timeout_s
    assert write_job.SEND_WINDOW_S >= write_job.WRITE_MAX_RUN_S
    assert write_job.LOST_AFTER_S == write_job.lost_after_s(TransportLimits())


def worker_write(
    db: Any, *args: str, extra_env: dict[str, str] | None = None
) -> tuple[int, str]:
    """`python -m grading.worker write ...` against the test database; the loop stops at once."""
    import io
    import threading

    from test_fetch_cli import FakeMoodle

    from grading.worker import main as worker_main

    out, err, stop = io.StringIO(), io.StringIO(), threading.Event()
    stop.set()
    code = worker_main(
        ["write", *args],
        environ={**ENV, "GRADING_DATABASE_URL": URL, **(extra_env or {})},
        transport=FakeMoodle,
        out=out,
        err=err,
        stop=stop,
    )
    return code, err.getvalue()


def lost_write(db: Any) -> tuple[uuid.UUID, uuid.UUID]:
    """An old open attempt and its write job, running with an expired lease: a stopped worker's."""
    from grading.jobs.queue import JobQueue, JobRequest, QueueSettings

    db.execute("DELETE FROM grading.job WHERE type = 'write'")
    version = approved(db)
    left_open(db, version, 3600)
    job = JobQueue(db, QueueSettings()).enqueue(
        JobRequest(
            uuid.uuid4(),
            "write",
            "moodle53",
            6,
            f"write:{version}:w",
            version_id=version,
        )
    )
    db.execute(
        "UPDATE grading.job SET status = 'running', attempts = 1, lease_owner = 'write@w#1', "
        "lease_expires_at = now() - interval '1 minute', started_at = now() - interval '1 hour' "
        "WHERE id = %s",
        (job.id,),
    )
    return version, job.id


def job_status(db: Any, job: uuid.UUID) -> tuple[Any, ...]:
    return db.execute(
        "SELECT status, error_code FROM grading.job WHERE id = %s", (job,)
    ).fetchone()


def test_the_write_worker_ends_lost_writes_when_it_starts(database: Any) -> None:
    # Through `main`, not end_lost_writes itself (re-review on #468): the start of the worker is
    # what ends an attempt that no later job for the same approval ever meets.
    version, job = lost_write(database)
    assert worker_write(database) == (0, "")
    assert attempt(database, version)[:3] == ("unknown", "worker_lost", True)
    assert state(database, version) == "write_unknown"
    assert job_status(database, job) == ("failed", "worker_lost")


@pytest.mark.parametrize("mode", ["--dry-run", "--check"])
def test_the_write_worker_dry_run_and_check_end_nothing(
    database: Any, mode: str
) -> None:
    version, job = lost_write(database)
    code, _ = worker_write(database, mode)
    assert code == 0  # CLAUDE.md rule 9: these modes change nothing
    assert attempt(database, version)[:2] == ("intent", None)
    assert state(database, version) == "write_queued"
    assert job_status(database, job) == ("running", None)


def test_an_attempt_another_worker_ended_keeps_that_workers_outcome(
    database: Any, fake_reads: Any
) -> None:
    # `_end` changes the version and audits only when its own update ended the attempt.
    version = approved(database)

    class Overtaken(Moodle):
        def write_draft_grade(
            self, params: Any, max_grade: object, context: Any
        ) -> WriteResult:
            database.execute(  # another worker (recovery) ends the attempt meanwhile
                "UPDATE grading.write_attempt SET status = 'unknown', error_code = 'worker_lost', "
                "finished_at = now() WHERE version_id = %s",
                (version,),
            )
            database.execute(
                "UPDATE grading.submission_version SET state = 'write_unknown' WHERE id = %s",
                (version,),
            )
            return super().write_draft_grade(params, max_grade, context)

    before = audits(database, version)
    assert write(database, version, Overtaken()) == "already_ended"
    assert attempt(database, version)[:2] == ("unknown", "worker_lost")
    assert state(database, version) == "write_unknown"
    assert audits(database, version) == before  # no entry of this worker's


def audits(db: Any, version: uuid.UUID) -> int:
    return int(
        db.execute(
            "SELECT count(*) FROM shared.audit_log WHERE object_ids->>'version' = %s",
            (str(version),),
        ).fetchone()[0]
    )


# --- the preconditions checked before the intent (design §10.1; precondition 2, 3, 5, 12) -------


@pytest.mark.parametrize(
    "changed",
    [
        {"attempt_number": 1},  # a new attempt
        {
            "time_modified": 1796000999
        },  # the learner changed the submission after the fetch
        {"status": "draft"},  # reverted to draft
    ],
)
def test_a_submission_changed_since_the_fetch_makes_the_version_stale(
    database: Any, fake_reads: Any, changed: dict[str, Any]
) -> None:
    version, moodle = approved(database), Moodle()
    row = Row()
    for name, value in changed.items():
        setattr(row, name, value)
    SUBMISSIONS[:] = [row]
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, moodle)
    assert raised.value.code == "submission_changed"
    assert state(database, version) == "stale"  # design §5.4: never written
    assert moodle.writes == [] and attempt(database, version) is None


def test_a_learner_missing_from_moodle_is_a_changed_submission(
    database: Any, fake_reads: Any
) -> None:
    version = approved(database)
    SUBMISSIONS[:] = [Row(user_id=99)]
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert (
        raised.value.code == "submission_changed"
        and state(database, version) == "stale"
    )


def test_a_snapshot_without_the_identifying_fields_blocks_the_write(
    database: Any, fake_reads: Any
) -> None:
    version = approved(database)
    database.execute(
        "UPDATE grading.submission_version SET moodle_snapshot = moodle_snapshot - 'time_modified' "
        "WHERE id = %s",
        (version,),
    )
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert raised.value.code == "snapshot_incomplete"
    assert state(database, version) == "approved"


@pytest.mark.parametrize(
    ("setting", "value", "code"),
    [
        ("grading_type", "scale", "not_graded_in_points"),
        ("marking_workflow", False, "marking_workflow_off"),
        ("marking_allocation", 1, "multiple_marking"),
        (
            "marking_allocation",
            None,
            "multiple_marking",
        ),  # absent: refused (the guide, 26 Nov)
    ],
)
def test_an_assignment_setting_that_forbids_the_write_sends_nothing(
    database: Any, fake_reads: Any, setting: str, value: Any, code: str
) -> None:
    version, moodle = approved(database), Moodle()
    setattr(fake_reads[0], setting, value)
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, moodle)
    assert raised.value.code == code
    assert moodle.writes == [] and attempt(database, version) is None
    assert state(database, version) == "approved"


def test_the_grade_and_state_before_are_kept_for_the_mentors_undo(
    database: Any, fake_reads: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = approved(database)
    monkeypatch.setattr(
        write_job,
        "read_grade_before",
        lambda client, assignment, learner: GradeBefore("6.00000", True, "inmarking"),
    )
    assert write(database, version, Moodle()) == "written"
    previous = database.execute(
        "SELECT previous_state FROM grading.write_attempt WHERE version_id = %s",
        (version,),
    ).fetchone()[0]
    assert previous == {
        "grade": "6.00000",
        "grade_read": True,
        "state": "inmarking",
        "feedback": "not_readable",
    }


def test_the_handler_fails_a_changed_submission_with_its_code(
    database: Any, fake_reads: Any
) -> None:
    import threading

    version = approved(database)
    SUBMISSIONS[:] = [Row(time_modified=1)]
    job = Job(
        uuid.uuid4(),
        uuid.uuid4(),
        "write",
        "moodle53",
        6,
        version,
        {},
        "running",
        1,
        1,
        "w",
        None,
    )
    handler = write_job.write_handler(
        lambda: psycopg.connect(URL, autocommit=True),  # type: ignore[union-attr]
        lambda: Moodle(),  # type: ignore[arg-type, return-value]
        ENV,
    )
    with pytest.raises(Failed) as raised:
        handler(JobContext(job, threading.Event()))
    assert (
        raised.value.code == "submission_changed"
        and state(database, version) == "stale"
    )


# --- the site's own Moodle limits set the recovery wait (Akshita's approval note on #468) ---------

# With a 300 s socket timeout the wait is 120 + 120 + 300 + 60 = 600 s; with the defaults, 330 s.
SLOW_SITE = {"MOODLE_WS_TIMEOUT_S": "300"}
MIDDLE_AGED_S = 400  # past the default wait, inside the slow site's


def test_the_recovery_wait_follows_the_sites_moodle_limits() -> None:
    from moodle_ws import load_limits

    assert write_job.lost_after_s(load_limits(SLOW_SITE)) == 600
    assert write_job.LOST_AFTER_S < MIDDLE_AGED_S < 600


def test_the_worker_start_uses_the_sites_limits(database: Any, fake_reads: Any) -> None:
    version, job = lost_write(database)
    database.execute(
        "UPDATE grading.write_attempt SET created_at = now() - make_interval(secs => %s) "
        "WHERE version_id = %s",
        (MIDDLE_AGED_S, version),
    )
    assert worker_write(database, extra_env=SLOW_SITE) == (0, "")
    assert (
        attempt(database, version)[0] == "intent"
    )  # its send may still be running there
    assert worker_write(database) == (0, "")  # the default limits: past the wait
    assert attempt(database, version)[:2] == ("unknown", "worker_lost")


def test_the_handler_uses_the_sites_limits(database: Any, fake_reads: Any) -> None:
    import threading

    version = approved(database)
    left_open(database, version, MIDDLE_AGED_S)
    job = Job(
        uuid.uuid4(),
        uuid.uuid4(),
        "write",
        "moodle53",
        6,
        version,
        {},
        "running",
        1,
        1,
        "w",
        None,
    )
    handler = write_job.write_handler(
        lambda: psycopg.connect(URL, autocommit=True),  # type: ignore[union-attr]
        lambda: Moodle(),  # type: ignore[arg-type, return-value]
        {**ENV, **SLOW_SITE},
    )
    handler(
        JobContext(job, threading.Event())
    )  # in_progress: the job ends, nothing is ended
    assert attempt(database, version)[0] == "intent"


# --- small points of the review on #468 -----------------------------------------------------------


def test_a_null_feedback_is_written_as_no_feedback(
    database: Any, fake_reads: Any
) -> None:
    version = make_version(database)
    drafts = make_drafts(database, version)
    decide(database, version, drafts, "1", "approve", 5)
    database.execute(
        "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
        "approver_sub, before, after) VALUES (%s, %s, '2', 'approve', 'mentor-sub-1', '{}'::jsonb, "
        '\'{"score": 4, "feedback": null}\'::jsonb)',
        (version, drafts),
    )
    moodle = Moodle()
    write(database, version, moodle)
    comment = moodle.writes[0]["params"]["plugindata"]["assignfeedbackcomments_editor"][
        "text"
    ]
    assert "None" not in comment and comment.endswith("Report: 4 / 4")


def test_a_score_that_is_not_a_number_is_an_approval_without_score(
    database: Any, fake_reads: Any
) -> None:
    version = make_version(database)
    drafts = make_drafts(database, version)
    decide(database, version, drafts, "1", "approve", 5)
    database.execute(
        "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
        "approver_sub, before, after) VALUES (%s, %s, '2', 'approve', 'mentor-sub-1', '{}'::jsonb, "
        '\'{"score": "NaN", "feedback": "x"}\'::jsonb)',
        (version, drafts),
    )
    with pytest.raises(write_job.NotWritable) as raised:
        write(database, version, Moodle())
    assert raised.value.code == "approval_without_score"


# --- the write kind of the worker command (review on #468, point 4) ----------------------------


def test_write_dry_run_and_check_list_only_queued_write_jobs(database: Any) -> None:
    import io
    import threading

    from test_fetch_cli import FakeMoodle

    from grading.jobs.queue import JobQueue, JobRequest, QueueSettings
    from grading.worker import main as worker_main

    database.execute("DELETE FROM grading.job WHERE type = 'write'")
    queued, crashed = make_version(database), make_version(database)
    q = JobQueue(database, QueueSettings())
    waiting = q.enqueue(
        JobRequest(
            uuid.uuid4(), "write", "moodle53", 6, f"write:{queued}:q", version_id=queued
        )
    )
    lost = q.enqueue(
        JobRequest(
            uuid.uuid4(),
            "write",
            "moodle53",
            7,
            f"write:{crashed}:c",
            version_id=crashed,
        )
    )
    database.execute(
        "UPDATE grading.job SET status = 'running', attempts = 1, lease_owner = 'write@w#1', "
        "lease_expires_at = now() - interval '1 minute', started_at = now() WHERE id = %s",
        (lost.id,),
    )
    env = {**ENV, "GRADING_DATABASE_URL": URL}

    def run(*args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        stop = threading.Event()
        stop.set()
        code = worker_main(
            ["write", *args],
            environ=env,
            transport=FakeMoodle,
            out=out,
            err=err,
            stop=stop,
        )
        return code, out.getvalue(), err.getvalue()

    code, out, _ = run("--dry-run")
    assert code == 0 and "1 write job(s)" in out
    assert str(waiting.id) in out and str(lost.id) not in out
    # The crashed job's course 7 is not asked for: only the queued job's course 6, which Moodle shows.
    code, out, err = run("--check")
    assert (code, err) == (0, "") and "1 course(s)" in out

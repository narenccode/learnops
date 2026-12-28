"""The write retry against PostgreSQL 16 (FR-G-06; design §6.1, §10.1; PRD C3.8, OPS-06).

`retry_write` and the write worker on the migrated throwaway database: which attempts can be retried,
that a retry is a new attempt with its own key that runs every check again, and that two clicks queue
one job. Skipped without TEST_DATABASE_URL. Test data only.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from test_web_course_access import LINK, MENTOR
from test_write_job_postgres import (
    URL,
    Moodle,
    approved,
    decide,
    install_fake_reads,
    migrated,
    state,
)

from grading.jobs import write_job
from grading.jobs.queue import QueueSettings
from grading.web.course_access import CourseAccess
from grading.web.retry_route import PostgresRetries, Retried
from moodle_ws.grade_write import Outcome

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
ACCESS = CourseAccess(MENTOR, LINK)  # moodle53, course 6: the course the helpers seed


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    yield from migrated()


@pytest.fixture(autouse=True)
def reads(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_reads(monkeypatch)


def retries() -> PostgresRetries:
    return PostgresRetries(URL, 5.0, QueueSettings())


def written(
    db: Any, outcome: Outcome, *, uncertain: bool = False
) -> tuple[uuid.UUID, uuid.UUID]:
    """A fully approved version written once with `outcome`; its id and the attempt's."""
    version = approved(db)
    write_job.write_version(
        Moodle(outcome, uncertain=uncertain), db, "moodle53", 6, version
    )  # type: ignore[arg-type]
    return version, latest(db, version)


def latest(db: Any, version: uuid.UUID) -> uuid.UUID:
    return db.execute(
        "SELECT id FROM grading.write_attempt WHERE version_id = %s "
        "ORDER BY created_at DESC, id DESC LIMIT 1",
        (version,),
    ).fetchone()[0]


def jobs(db: Any, version: uuid.UUID) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT id, idempotency_key, payload, requested_by FROM grading.job "
        "WHERE type = 'write' AND version_id = %s ORDER BY created_at",
        (version,),
    ).fetchall()


def audits(db: Any, attempt: uuid.UUID) -> list[Any]:
    return [
        row[0]
        for row in db.execute(
            "SELECT object_ids FROM shared.audit_log WHERE action = 'write.retry' "
            "AND object_ids->>'attempt' = %s",
            (str(attempt),),
        ).fetchall()
    ]


def test_a_refused_write_is_retried_as_a_new_fully_checked_attempt(
    database: Any,
) -> None:
    version, first = written(database, Outcome.REFUSED_ALREADY_GRADED)
    key = database.execute(
        "SELECT idempotency_key FROM grading.write_attempt WHERE id = %s", (first,)
    ).fetchone()[0]

    outcome = retries().retry(ACCESS, first)

    assert isinstance(outcome, Retried) and outcome.retry == 1
    ((job, job_key, payload, requested_by),) = jobs(database, version)
    assert (job, job_key, payload, requested_by) == (
        outcome.job_id,
        f"{key}:r1",
        {"retry": 1},
        "mentor-sub-1",
    )
    assert state(database, version) == "write_queued"
    assert audits(database, first) == [
        {
            "attempt": str(first),
            "job": str(job),
            "retry": 1,
            "site": "moodle53",
            "course": 6,
        }
    ]
    # The worker runs the retry as its own attempt; the first one stays as it ended.
    moodle = Moodle(Outcome.VERIFIED)
    status = write_job.write_version(moodle, database, "moodle53", 6, version, retry=1)  # type: ignore[arg-type]
    assert status == "written" and len(moodle.writes) == 1
    rows = database.execute(
        "SELECT idempotency_key, status FROM grading.write_attempt WHERE version_id = %s "
        "ORDER BY created_at",
        (version,),
    ).fetchall()
    assert rows == [(key, "refused"), (f"{key}:r1", "written")]


def test_two_clicks_queue_one_job(database: Any) -> None:
    version, first = written(database, Outcome.REFUSED_LOCKED)
    one, two = retries().retry(ACCESS, first), retries().retry(ACCESS, first)
    assert isinstance(one, Retried) and isinstance(two, Retried)
    assert one.job_id == two.job_id and len(jobs(database, version)) == 1


def test_an_unknown_write_is_retried_but_one_moodle_already_holds_is_confirmed_instead(
    database: Any,
) -> None:
    _, unknown = written(database, Outcome.NOT_VERIFIED, uncertain=True)
    assert isinstance(retries().retry(ACCESS, unknown), Retried)
    version, holds = written(database, Outcome.NEEDS_MENTOR_CONFIRMATION)
    assert retries().retry(ACCESS, holds) == "not_retryable"
    assert jobs(database, version) == [] and audits(database, holds) == []


@pytest.mark.parametrize(
    ("outcome", "uncertain"),
    [(Outcome.VERIFIED, False), (Outcome.NOT_VERIFIED, False)],
    ids=["written", "mismatch"],
)
def test_a_written_or_mismatched_write_is_never_retried(
    database: Any, outcome: Outcome, uncertain: bool
) -> None:
    version, attempt = written(database, outcome, uncertain=uncertain)
    before = state(database, version)
    assert retries().retry(ACCESS, attempt) == "not_retryable"
    assert jobs(database, version) == [] and state(database, version) == before


def test_only_the_latest_attempt_is_retried_and_the_next_retry_counts_on(
    database: Any,
) -> None:
    version, first = written(database, Outcome.REFUSED_ALREADY_GRADED)
    retries().retry(ACCESS, first)
    write_job.write_version(
        Moodle(Outcome.REFUSED_ALREADY_GRADED),
        database,
        "moodle53",
        6,
        version,
        retry=1,
    )  # type: ignore[arg-type]
    second = latest(database, version)
    assert retries().retry(ACCESS, first) == "superseded"
    outcome = retries().retry(ACCESS, second)
    assert isinstance(outcome, Retried) and outcome.retry == 2


def test_another_course_or_an_unknown_attempt_is_not_found(database: Any) -> None:
    version, attempt = written(database, Outcome.REFUSED_LOCKED)
    other = CourseAccess(MENTOR, type(LINK)("moodle53", 7, "OTHER"))
    assert retries().retry(other, attempt) == "not_found"
    assert retries().retry(ACCESS, uuid.uuid4()) == "not_found"
    assert jobs(database, version) == []


def test_changed_approvals_are_not_a_retry(database: Any) -> None:
    version, attempt = written(database, Outcome.REFUSED_LOCKED)
    drafts = database.execute(
        "SELECT draft_set_id FROM grading.write_attempt WHERE id = %s", (attempt,)
    ).fetchone()[0]
    head = database.execute(
        "SELECT id FROM grading.approval WHERE draft_set_id = %s AND criterion_key = '1'",
        (drafts,),
    ).fetchone()[0]
    decide(database, version, drafts, "1", "edit", 6, based_on=head)
    assert retries().retry(ACCESS, attempt) == "approvals_changed"
    assert jobs(database, version) == []


def test_a_stale_version_is_not_retried(database: Any) -> None:
    version, attempt = written(database, Outcome.REFUSED_LOCKED)
    database.execute(
        "UPDATE grading.submission_version SET state = 'stale' WHERE id = %s",
        (version,),
    )
    assert retries().retry(ACCESS, attempt) == "stale"
    assert jobs(database, version) == []


def test_when_the_audit_fails_nothing_is_queued(database: Any) -> None:
    version, attempt = written(database, Outcome.REFUSED_LOCKED)
    before = state(database, version)
    database.execute(
        "CREATE OR REPLACE FUNCTION shared.refuse_retry_audit() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN "
        "IF NEW.action = 'write.retry' THEN RAISE EXCEPTION 'audit refused'; END IF; "
        "RETURN NEW; END $$"
    )
    database.execute(
        "CREATE TRIGGER refuse_retry_audit BEFORE INSERT ON shared.audit_log "
        "FOR EACH ROW EXECUTE FUNCTION shared.refuse_retry_audit()"
    )
    try:
        from grading.web.retry_route import RetriesDown

        with pytest.raises(RetriesDown):
            retries().retry(ACCESS, attempt)
    finally:
        database.execute("DROP TRIGGER refuse_retry_audit ON shared.audit_log")
        database.execute("DROP FUNCTION shared.refuse_retry_audit()")
    assert jobs(database, version) == [] and state(database, version) == before

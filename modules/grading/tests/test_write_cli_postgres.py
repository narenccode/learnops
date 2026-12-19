"""`python -m grading write` on PostgreSQL 16 (FR-G-06; design §6.2, §10.1; PRD OPS-05).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database. The database, approval events and
Moodle reads are the write job tests' (`test_write_job_postgres`): the course lookup goes through
the fake Moodle transport, the assignment and submission reads are the fakes of `fake_reads`. Nothing
is sent to Moodle by the command in any test. Test data only.
"""

from __future__ import annotations

import io
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from test_fetch_cli import ENV, FakeMoodle
from test_write_job_postgres import (
    SUBMISSIONS,
    URL,
    Assignment,
    Row,
    approved,
    install_fake_reads,
    make_drafts,
    make_version,
    migrated,
    state,
)

from grading.cli import main as grading_main

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    yield from migrated()


@pytest.fixture
def fake_reads(monkeypatch: pytest.MonkeyPatch) -> list[Assignment]:
    return install_fake_reads(monkeypatch)


def grading_write(*args: str, approved_only: bool = True) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    argv = ["write", "--site", "moodle53", "--course-shortname", "DEMO", *args]
    if approved_only:
        argv.append("--approved-only")
    code = grading_main(
        argv,
        environ={**ENV, "GRADING_DATABASE_URL": URL},
        transport=FakeMoodle,
        out=out,
        err=err,
    )
    return code, out.getvalue(), err.getvalue()


def fresh(db: Any) -> None:
    """Only this test's versions count: earlier ones are left out as stale, their jobs removed."""
    db.execute("UPDATE grading.submission_version SET state = 'stale'")
    db.execute("DELETE FROM grading.job WHERE type = 'write'")


def write_jobs(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT version_id, status, requested_by FROM grading.job WHERE type = 'write'"
    ).fetchall()


def audits(db: Any) -> int:
    return int(
        db.execute(
            "SELECT count(*) FROM shared.audit_log WHERE action = 'write.queue'"
        ).fetchone()[0]
    )


def waiting(db: Any) -> uuid.UUID:
    version = make_version(db)
    make_drafts(db, version)  # drafted, not yet reviewed
    return version


def test_a_normal_run_queues_only_fully_approved_versions(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    ready, pending = approved(database), waiting(database)
    before = audits(database)
    code, out, err = grading_write()
    assert (code, err) == (0, "")
    assert write_jobs(database) == [(ready, "queued", "cli:grading-write")]
    assert state(database, ready) == "write_queued"
    assert state(database, pending) != "write_queued"
    assert "Queued 1 write job(s)" in out and "1 waiting for review" in out
    assert audits(database) == before + 1  # one entry for the run, ids and counts only


def test_the_same_approval_is_never_queued_twice(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    approved(database)
    assert grading_write()[0] == 0
    code, out, _ = grading_write()
    assert code == 0 and "Queued 0 write job(s)" in out and "1 already queued" in out
    assert len(write_jobs(database)) == 1


def test_the_dry_run_lists_each_version_and_changes_nothing(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    ready, pending = approved(database), waiting(database)
    before = audits(database)
    code, out, err = grading_write("--dry-run")
    assert (code, err) == (0, "")
    assert "1 ready, 1 waiting for review, 0 refused" in out
    assert f"version {ready} (learner 21): ready: 9 / 10" in out
    assert "before: grade none, state inmarking" in out
    assert f"version {pending} (learner 21): waiting for review (not_approved)" in out
    assert "Feedback for" not in out  # never the feedback text, only its length
    assert write_jobs(database) == [] and audits(database) == before
    assert state(database, ready) == "approved"


def test_a_send_the_gate_stopped_is_explained_by_the_dry_run(
    database: Any, fake_reads: Any
) -> None:
    # Akshita's approval note on #468: the sentence for `send_stopped` is shown next to its code.
    from grading.jobs import write_job

    fresh(database)
    version = approved(database)
    assert grading_write()[0] == 0  # queued
    write_job._intent(  # noqa: SLF001 - the attempt as the gate leaves it
        database, write_job.approved_version(database, version), {"grade": "9"}
    )
    database.execute(
        "UPDATE grading.write_attempt SET status = 'refused', error_code = 'send_stopped', "
        "finished_at = now() WHERE version_id = %s",
        (version,),
    )
    code, out, _ = grading_write("--dry-run")
    assert code == 0 and "attempt refused (send_stopped). The grade was not sent" in out
    assert "approve a criterion again" in out


def test_a_queued_version_without_an_attempt_shows_no_attempt(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    approved(database)
    assert grading_write()[0] == 0
    code, out, _ = grading_write("--dry-run")
    assert (
        code == 0
        and "(queued)" in out
        and "attempt" not in out.split("(queued)")[1][:20]
    )


def test_a_changed_submission_is_reported_not_marked_stale_by_a_dry_run(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    version = approved(database)
    SUBMISSIONS[:] = [Row(time_modified=1)]
    code, out, _ = grading_write("--dry-run")
    assert code == 0 and "refused: submission_changed" in out
    assert (
        state(database, version) == "approved"
    )  # read only: the worker marks it stale


def test_check_is_exit_0_when_nothing_is_refused(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    approved(database)
    waiting(database)  # not approved yet is not a problem
    code, out, _ = grading_write("--check")
    assert code == 0 and "OK: no approved version is refused; 1 ready" in out
    assert write_jobs(database) == []


def test_check_is_exit_1_and_lists_a_refused_version(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    version = approved(database)
    fake_reads[0].marking_workflow = False
    code, out, _ = grading_write("--check")
    assert code == 1
    assert f"version {version} (learner 21): refused: marking_workflow_off" in out
    assert write_jobs(database) == [] and state(database, version) == "approved"


def test_a_normal_run_does_not_queue_a_refused_version(
    database: Any, fake_reads: Any
) -> None:
    fresh(database)
    version = approved(database)
    fake_reads[0].marking_allocation = 1
    code, out, _ = grading_write()
    assert code == 0 and "Queued 0 write job(s)" in out and "1 refused" in out
    assert write_jobs(database) == [] and state(database, version) == "approved"


class Recording:
    """The command's own connection, with the statements it runs."""

    def __init__(self, connection: Any) -> None:
        self.connection, self.statements = connection, []

    def execute(self, query: str, *args: Any) -> Any:
        self.statements.append(query)
        return self.connection.execute(query, *args)

    def transaction(self) -> Any:
        return self.connection.transaction()

    def __enter__(self) -> Recording:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.connection.close()


@pytest.mark.parametrize("mode", ["dry-run", "check"])
def test_the_dry_run_and_check_session_is_read_only(
    database: Any, fake_reads: Any, mode: str
) -> None:
    # CLAUDE.md rule 9 held by the database itself: the first statement makes the session read-only.
    import psycopg

    from grading import write_cli

    used: list[Recording] = []

    def connect(url: str) -> Recording:
        used.append(Recording(psycopg.connect(url, autocommit=True)))
        return used[-1]

    fresh(database)
    approved(database)
    settings = {
        "site": "moodle53",
        "course-shortname": "DEMO",
        "approved-only": True,
        mode: True,
    }
    env = {**ENV, "GRADING_DATABASE_URL": URL}
    write_cli.run(settings, env, FakeMoodle, connect, io.StringIO(), io.StringIO())
    assert (
        used[0].statements[0] == "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"
    )


def test_a_course_that_is_not_found_is_exit_2(database: Any, fake_reads: Any) -> None:
    out, err = io.StringIO(), io.StringIO()
    code = grading_main(
        [
            "write",
            "--site",
            "moodle53",
            "--course-shortname",
            "NONE",
            "--approved-only",
        ],
        environ={**ENV, "GRADING_DATABASE_URL": URL},
        transport=lambda: FakeMoodle(course_found=False),
        out=out,
        err=err,
    )
    assert code == 2 and err.getvalue()

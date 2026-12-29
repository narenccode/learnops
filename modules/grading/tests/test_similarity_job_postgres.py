"""The similarity job on PostgreSQL 16 (FR-G-04; design §3.1, §5.3; Q49 and Q68, decided by the guide
on 20 Dec 2026).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. Test data only: fingerprints are made-up hash sets, so each score is known exactly.
"""

from __future__ import annotations

import io
import json
import os
import threading
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import pytest

from grading import messages
from grading.jobs import similarity_job
from grading.jobs.queue import Job
from grading.jobs.runner import Failed, JobContext
from grading.similarity.code_fingerprint import code_method_version
from grading.similarity.settings import SimilaritySettings
from grading.worker import main as worker_main

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
METHOD = SimilaritySettings().method.version  # winnow1-k7-w4
SITE, COURSE, ASSIGNMENT = "moodle53", 6, "week-2-project"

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
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")  # the migration runner makes it
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        for table in CLEAN:
            conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


CLEAN = (
    "grading.job",
    "grading.similarity_flag",
    "grading.similarity_fingerprint",
    "grading.submission_version",
    "grading.marking_table_snapshot",
)


@pytest.fixture
def db(database: Any) -> Any:
    for table in CLEAN:
        database.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    return database


def version(
    db: Any,
    learner: int,
    *,
    state: str = "fetched",
    assignment: str = ASSIGNMENT,
    course: int = COURSE,
) -> uuid.UUID:
    table = db.execute(
        "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, "
        "assignment_idnumber, table_hash, parsed) VALUES (%s, %s, %s, %s, '{}'::jsonb) "
        "RETURNING id",
        (SITE, course, assignment, uuid.uuid4().hex * 2),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id, state) VALUES "
        "(%s, %s, %s, %s, %s, '{}'::jsonb, %s, %s) RETURNING id",
        (
            SITE,
            course,
            assignment,
            learner,
            f"0:{uuid.uuid4().int % 10**9}",
            table,
            state,
        ),
    ).fetchone()[0]


def prints(
    db: Any,
    version_id: uuid.UUID,
    hashes: Iterable[int],
    *,
    kind: str = "report",
    method: str = METHOD,
) -> None:
    value = {"hashes": [[h, kind, i + 1] for i, h in enumerate(hashes)]}
    db.execute(
        "INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, "
        "fingerprint, status) VALUES (%s, %s, %s, %s::jsonb, 'ok')",
        (version_id, kind, method, json.dumps(value)),
    )


def not_checked(db: Any, version_id: uuid.UUID) -> None:
    db.execute(
        "INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, "
        "fingerprint, status) VALUES (%s, 'report', %s, '{}'::jsonb, 'not_checked')",
        (version_id, METHOD),
    )


def flags(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT version_a, version_b, kind, score, threshold, method_version "
        "FROM grading.similarity_flag ORDER BY kind, version_a, version_b"
    ).fetchall()


def compare(db: Any, **settings: Any) -> similarity_job.Outcome:
    return similarity_job.compare_cohort(
        db, SITE, COURSE, ASSIGNMENT, SimilaritySettings(**settings)
    )


# 10 hashes each; HALF shares 5 of SAME's 10, so the pair scores exactly 0.5.
SAME = range(1, 11)
HALF = [*range(1, 6), *range(101, 106)]
OTHER = range(201, 211)


def test_a_similar_pair_is_flagged_once_smaller_id_first_and_an_unrelated_one_is_not(
    db: Any,
) -> None:
    a, b, c = version(db, 21), version(db, 22), version(db, 23)
    prints(db, a, SAME)
    prints(db, b, HALF)
    prints(db, c, OTHER)
    outcome = compare(db)
    assert (outcome.cohort, outcome.compared["report"], outcome.stored) == (3, 3, 1)
    first, second = sorted([a, b])
    assert flags(db) == [(first, second, "report", 0.5, 0.4, METHOD)]


def test_the_score_is_the_larger_containment_ratio() -> None:
    from grading.similarity.fingerprint import Fingerprint, Mark

    small = Fingerprint(tuple(Mark(h, "r", 1) for h in range(1, 5)))
    large = Fingerprint(tuple(Mark(h, "r", 1) for h in range(1, 21)))
    a, b = uuid.UUID(int=1), uuid.UUID(int=2)
    # 4 shared: 4/4 of the small side, 4/20 of the large; the pair scores 1.0, not 0.2.
    (pair,) = similarity_job.flag_pairs({a: small, b: large}, "report", 0.9)
    assert (pair.version_a, pair.version_b, pair.score) == (a, b, 1.0)


def test_each_kind_uses_its_own_threshold(db: Any) -> None:
    a, b = version(db, 21), version(db, 22)
    code_method = code_method_version(SimilaritySettings().method)
    for kind, method in (("report", METHOD), ("code", code_method)):
        prints(db, a, SAME, kind=kind, method=method)
        prints(db, b, HALF, kind=kind, method=method)
    # 0.5 reaches the report threshold 0.45 but not the code threshold 0.6.
    outcome = compare(db, threshold_report=0.45, threshold_code=0.6)
    assert outcome.compared == {"report": 2, "code": 2}  # both kinds were read
    assert [row[2:5] for row in flags(db)] == [("report", 0.5, 0.45)]


def test_only_each_learners_current_version_of_this_assignment_is_compared(
    db: Any,
) -> None:
    a = version(db, 21)
    prints(db, a, SAME)
    # Each of these matches `a` exactly, and none may be compared with it.
    old = version(db, 22, state="stale")  # replaced by a resubmission
    other_assignment = version(db, 23, assignment="week-3-project")
    other_course = version(db, 24, course=7)
    own_older = version(db, 21, state="stale")  # the same learner's earlier version
    for v in (old, other_assignment, other_course, own_older):
        prints(db, v, SAME)
    outcome = compare(db)
    assert outcome.cohort == 1 and flags(db) == []


def test_a_not_checked_or_other_method_fingerprint_is_left_out(db: Any) -> None:
    a, b, c = version(db, 21), version(db, 22), version(db, 23)
    prints(db, a, SAME)
    not_checked(db, b)
    prints(db, c, SAME, method="winnow1-k9-w6")
    outcome = compare(db)
    # Only `a` has a usable fingerprint: nothing to compare, and b shows "not checked".
    assert outcome.compared == {"report": 1, "code": 0} and flags(db) == []


def test_a_second_run_keeps_the_flag_and_the_mentors_acknowledgement(db: Any) -> None:
    a, b = version(db, 21), version(db, 22)
    prints(db, a, SAME)
    prints(db, b, SAME)
    assert compare(db).stored == 1
    db.execute(
        "UPDATE grading.similarity_flag SET acknowledged_by = 'mentor-sub-1', "
        "acknowledged_at = now()"
    )
    again = compare(db)
    assert (again.flagged, again.stored) == (1, 0)
    assert db.execute(
        "SELECT count(*), min(acknowledged_by) FROM grading.similarity_flag"
    ).fetchone() == (1, "mentor-sub-1")


def test_a_cohort_above_the_limit_is_refused_and_nothing_is_stored(db: Any) -> None:
    for learner in (21, 22, 23):
        prints(db, version(db, learner), SAME)
    with pytest.raises(Failed) as refused:
        compare(db, max_cohort=2)
    assert refused.value.code == "cohort_too_large" and flags(db) == []


def test_a_job_that_lost_its_lease_stores_nothing(db: Any) -> None:
    a, b = version(db, 21), version(db, 22)
    prints(db, a, SAME)
    prints(db, b, SAME)
    outcome = similarity_job.compare_cohort(
        db, SITE, COURSE, ASSIGNMENT, SimilaritySettings(), held=lambda: False
    )
    assert outcome.status == "lease_lost" and flags(db) == []


def test_a_resubmission_is_fenced_against_similarity_cohort_and_flag_writes(
    db: Any,
) -> None:
    old, peer = version(db, 21), version(db, 22)
    prints(db, old, SAME)
    prints(db, peer, SAME)
    snapshot = db.execute(
        "SELECT marking_table_snapshot_id FROM grading.submission_version WHERE id = %s",
        (old,),
    ).fetchone()[0]
    replacement: uuid.UUID
    result: list[similarity_job.Outcome] = []
    started, finished = threading.Event(), threading.Event()

    with psycopg.connect(URL) as fetch_db, psycopg.connect(URL) as similarity_db:
        with fetch_db.transaction():
            fetch_db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"grading.versions:{SITE}:{COURSE}:{ASSIGNMENT}",),
            )
            fetch_db.execute(
                "UPDATE grading.submission_version SET state = 'stale' WHERE id = %s",
                (old,),
            )
            replacement = fetch_db.execute(
                "INSERT INTO grading.submission_version "
                "(site_id, moodle_course_id, assignment_idnumber, learner_ref, version_key, "
                "moodle_snapshot, marking_table_snapshot_id, state) VALUES "
                "(%s, %s, %s, 21, %s, '{}'::jsonb, %s, 'fetched') RETURNING id",
                (SITE, COURSE, ASSIGNMENT, f"1:{uuid.uuid4().int % 10**9}", snapshot),
            ).fetchone()[0]
            prints(fetch_db, replacement, SAME)

            def run_similarity() -> None:
                started.set()
                try:
                    result.append(
                        similarity_job.compare_cohort(
                            similarity_db,
                            SITE,
                            COURSE,
                            ASSIGNMENT,
                            SimilaritySettings(),
                        )
                    )
                finally:
                    finished.set()

            worker = threading.Thread(target=run_similarity)
            worker.start()
            assert started.wait(2)
            # It cannot finish by reading the old cohort while the fetch owns the fence.
            assert not finished.wait(0.1)

        assert finished.wait(5)
        worker.join()
        assert len(result) == 1 and result[0].cohort == 2

    rows = flags(db)
    assert len(rows) == 1
    assert {rows[0][0], rows[0][1]} == {replacement, peer}
    assert old not in {rows[0][0], rows[0][1]}


# --- the queue, the handler and the worker command -----------------------------------------------


def held_job(db: Any, payload: dict[str, Any], expires: str = "1 minute") -> Job:
    """A `similarity` job leased to worker "w", as the runner's claim leaves it."""
    job_id, run_id = db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, payload, status, "
        "attempts, max_attempts, lease_owner, lease_expires_at, idempotency_key, started_at) "
        "VALUES (gen_random_uuid(), 'similarity', %s, %s, %s::jsonb, 'running', 1, 5, 'w', "
        "now() + %s::interval, %s, now()) RETURNING id, run_id",
        (SITE, COURSE, json.dumps(payload), expires, f"similarity:{uuid.uuid4()}"),
    ).fetchone()
    return Job(job_id, run_id, "similarity", SITE, COURSE, None, payload,
               "running", 1, 5, "w", None)  # fmt: skip


def connect() -> Any:
    assert psycopg is not None
    return psycopg.connect(URL, autocommit=True)


def test_one_job_is_queued_per_assignment_method_and_run(db: Any) -> None:
    from grading.jobs.queue import QueueSettings

    run = uuid.uuid4()
    for _ in range(2):  # the same run asks twice: one job
        similarity_job.queue_similarity(
            db, QueueSettings(), run, SITE, COURSE, ASSIGNMENT, METHOD
        )
    similarity_job.queue_similarity(
        db, QueueSettings(), uuid.uuid4(), SITE, COURSE, ASSIGNMENT, METHOD
    )
    rows = db.execute(
        "SELECT idempotency_key, payload FROM grading.job WHERE type = 'similarity' "
        "ORDER BY created_at"
    ).fetchall()
    assert len(rows) == 2
    assert rows[0] == (
        f"similarity:{SITE}:{COURSE}:{ASSIGNMENT}:{METHOD}:{run}",
        {"assignment": ASSIGNMENT},
    )


@pytest.mark.parametrize("payload", [{}, {"assignment": ""}, {"assignment": 7}])
def test_the_handler_fails_a_bad_payload_before_connecting(
    payload: dict[str, Any],
) -> None:
    def no_connection() -> Any:
        raise AssertionError("no connection for a bad payload")

    job = Job(uuid.uuid4(), uuid.uuid4(), "similarity", SITE, COURSE, None, payload,
              "running", 1, 5, "w", None)  # fmt: skip
    handler = similarity_job.similarity_handler(no_connection, SimilaritySettings())
    with pytest.raises(Failed) as failed:
        handler(JobContext(job, threading.Event()))
    assert failed.value.code == "bad_payload"


def test_the_handler_compares_on_its_own_connection_and_closes_it(db: Any) -> None:
    a, b = version(db, 21), version(db, 22)
    prints(db, a, SAME)
    prints(db, b, SAME)
    opened: list[Any] = []

    def counted() -> Any:
        opened.append(connect())
        return opened[-1]

    job = held_job(db, {"assignment": ASSIGNMENT})
    handler = similarity_job.similarity_handler(counted, SimilaritySettings())
    handler(JobContext(job, threading.Event()))
    assert len(flags(db)) == 1 and len(opened) == 1 and opened[0].closed


@pytest.mark.parametrize("how", ["keeper_event", "expired_in_the_database"])
def test_the_handler_of_a_job_without_its_lease_stores_nothing(
    db: Any, how: str
) -> None:
    a, b = version(db, 21), version(db, 22)
    prints(db, a, SAME)
    prints(db, b, SAME)
    lost = threading.Event()
    if how == "keeper_event":
        lost.set()
    expires = "-1 second" if how == "expired_in_the_database" else "1 minute"
    job = held_job(db, {"assignment": ASSIGNMENT}, expires)
    similarity_job.similarity_handler(connect, SimilaritySettings())(
        JobContext(job, lost)
    )
    assert flags(db) == []


def run_worker(*args: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stop = threading.Event()
    stop.set()  # a normal run ends at once
    code = worker_main(
        ["similarity", *args],
        environ={"GRADING_DATABASE_URL": URL, **(env or {})},
        out=out,
        err=err,
        stop=stop,
    )
    return code, out.getvalue(), err.getvalue()


def test_check_reports_the_method_and_the_limit_and_reaches_no_moodle(db: Any) -> None:
    code, out, err = run_worker("--check", env={"GRADING_SIMILARITY_MAX_COHORT": "150"})
    assert (code, err) == (0, "")
    assert out.strip() == messages.WORKER_CHECK_OK_SIMILARITY.format(
        count=0, method=METHOD, most=150
    )


def test_dry_run_counts_the_similarity_jobs_and_claims_none(db: Any) -> None:
    held_job(
        db, {"assignment": ASSIGNMENT}, "-1 second"
    )  # its lease ran out: claimable
    code, out, _ = run_worker("--dry-run")
    assert code == 0 and "1 similarity job(s) would be claimed" in out


def test_a_bad_cohort_limit_stops_the_worker_at_the_start(db: Any) -> None:
    code, _, err = run_worker(env={"GRADING_SIMILARITY_MAX_COHORT": "5000"})
    assert code == 2 and "GRADING_SIMILARITY_MAX_COHORT" in err

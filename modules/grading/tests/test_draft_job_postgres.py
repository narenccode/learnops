"""The draft job on PostgreSQL 16 (FR-G-03; design §4.3d, §5.3, §9.5; §13 row 20).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the
end. The model is libs/model_interface's fake provider with scripted answers; every call is logged
to shared.model_calls by the real PostgresCallLogger. Test data only.
"""

from __future__ import annotations

import io
import json
import os
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_fetch_cli import ENV, FakeMoodle

import model_interface as model
from grading.http_ok import HttpOkResult
from grading.jobs import draft_job
from grading.jobs.fetch_job import fetch_course
from grading.jobs.http_check_job import http_check_handler
from grading.jobs.queue import Job
from model_interface.providers.transport import DEFAULT_TIMEOUT_S
from model_interface.runner import MAX_ATTEMPTS
from grading.jobs.runner import Failed, JobContext, Retry
from grading.worker import main as worker_main
from model_interface.call_log import reset_call_logger
from model_interface.providers import FakeProvider, get_provider, reset_provider
from model_interface.registry import DEFAULT_REGISTRY
from moodle_ws import MoodleClient, load_site

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
TABLE = {
    "points_total": 12,
    "criteria": [
        {"name": "Working demo", "points": 6, "full_marks_when": "It opens.",
         "checks": [{"name": "http_ok", "argument": "demo_url"}]},
        {"name": "Report", "points": 4, "full_marks_when": "Two choices explained.", "checks": []},
        {"name": "Repository", "points": 2, "full_marks_when": "Has a README.",
         "checks": [{"name": "repo_file", "argument": "README.md"}]},
    ],
}  # fmt: skip
REPORT = "I chose a queue because the jobs are slow, and Postgres because we know it."
ANSWER = {
    "criteria": [
        {"key": "1", "score": 6, "evidence": [{"kind": "check", "id": "1.1"}],
         "feedback": "The demo opens.", "needs_mentor_attention": False},
        {"key": "2", "score": 3,
         "evidence": [{"kind": "excerpt", "id": "excerpt:report", "quote": "I chose a queue"}],
         "feedback": "One choice is explained well.", "needs_mentor_attention": False},
    ]
}  # fmt: skip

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


@pytest.fixture
def db(database: Any) -> Any:
    for table in (
        "grading.draft",
        "grading.draft_set",
        "grading.submission_check",
        "grading.check_run",
        "grading.submission_excerpt",
        "grading.job",
        "grading.similarity_flag",
        "grading.similarity_fingerprint",
        "grading.submission_version",
        "grading.marking_table_snapshot",
        "grading.assignment_key",
        "shared.model_calls",
        "shared.audit_log",
    ):
        database.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    return database


@pytest.fixture
def fake(db: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeProvider]:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_ALLOW_FAKE", "true")
    monkeypatch.setenv("MODEL_PROVIDER", "fake")
    # grade_draft registers in the shared registry; give it an empty table for this test only, so
    # the library's own "nothing is registered" test still holds in the same run.
    monkeypatch.setattr(DEFAULT_REGISTRY, "_tasks", {})
    reset_provider()
    reset_call_logger()
    model.configure_call_logger(model.PostgresCallLogger(db))
    shared = get_provider()
    assert isinstance(shared, FakeProvider)
    yield shared
    reset_provider()
    reset_call_logger()


def version(
    db: Any, table: dict[str, Any] = TABLE, state: str = "fetched"
) -> uuid.UUID:
    snapshot = db.execute(
        "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, assignment_idnumber, "
        "table_hash, parsed) VALUES ('moodle53', 6, 'week-2', %s, %s::jsonb) RETURNING id",
        (uuid.uuid4().hex * 2, json.dumps(table)),
    ).fetchone()[0]
    return db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id, state) VALUES "
        "('moodle53', 6, 'week-2', 21, %s, '{}'::jsonb, %s, %s) RETURNING id",
        (f"0:{uuid.uuid4().int % 10**9}", snapshot, state),
    ).fetchone()[0]


def checked(db: Any, version_id: uuid.UUID, result: str = "pass") -> uuid.UUID:
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id",
        (version_id,),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, "
        "result, reason_code, evidence, learner_originated, duration_ms) VALUES (%s, '1.1', "
        "'http_ok', 'demo_url', %s, %s, 'HTTP 200 in 412 ms', false, 412)",
        (run, result, None if result == "pass" else "status_not_2xx"),
    )
    return run


def excerpt(db: Any, version_id: uuid.UUID, truncated: bool = False) -> None:
    db.execute(
        "INSERT INTO grading.submission_excerpt (version_id, source, text, truncated, expires_at) "
        "VALUES (%s, 'report', %s, %s, now() + interval '30 days')",
        (version_id, REPORT, truncated),
    )


def answer(
    fake: FakeProvider, db: Any, version_id: uuid.UUID, run: Any, *outputs: Any
) -> None:
    """Script the fake's answer for exactly the input the job will send."""
    parsed = db.execute(
        "SELECT s.parsed FROM grading.submission_version v JOIN grading.marking_table_snapshot s "
        "ON s.id = v.marking_table_snapshot_id WHERE v.id = %s",
        (version_id,),
    ).fetchone()[0]
    plan = draft_job.plan_draft(
        "week-2",
        parsed,
        draft_job._results(db, run),
        draft_job._excerpts(db, version_id),
    )
    assert plan.task_input is not None
    fake.add_response("grade_draft", plan.task_input.model_dump(mode="json"), *outputs)


def drafts(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT d.criterion_key, d.status, d.score, d.flags, d.evidence FROM grading.draft d "
        "ORDER BY d.criterion_key"
    ).fetchall()


def draft_set(db: Any) -> tuple[Any, ...]:
    return db.execute(
        "SELECT status, reason_code, prompt_version, model_call_id IS NOT NULL FROM grading.draft_set"
    ).fetchone()


def state(db: Any, version_id: uuid.UUID) -> str:
    return str(
        db.execute(
            "SELECT state FROM grading.submission_version WHERE id = %s", (version_id,)
        ).fetchone()[0]
    )


# --- one call, every criterion decided ----------------------------------------------------------


def test_a_version_is_drafted_with_one_call_and_each_criterion_decided(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, ANSWER)
    assert draft_job.draft_version(db, v, run) == "drafted"
    assert len(fake.requests) == 1
    assert draft_set(db) == ("ok", None, "grade_draft/v1", True)
    # The draft set names the row of its own call (Result.call_id, review of #482).
    assert db.execute(
        "SELECT m.task, m.outcome FROM grading.draft_set d "
        "JOIN shared.model_calls m ON m.id = d.model_call_id"
    ).fetchall() == [("grade_draft", "ok")]
    assert drafts(db) == [
        ("1", "ok", 6, [], [{"kind": "check", "id": "1.1"}]),
        ("2", "flagged", 3, ["judgement_not_checked"],
         [{"kind": "excerpt", "id": "excerpt:report", "quote": "I chose a queue"}]),
        ("3", "unavailable", None, ["checks_not_run"], []),
    ]  # fmt: skip
    assert state(db, v) == "drafted"
    sent = fake.requests[0].inputs
    # Identity-free; the criterion whose check cannot run is never sent.
    assert [c["key"] for c in sent["criteria"]] == ["1", "2"]
    assert "21" not in json.dumps(sent) and "moodle53" not in json.dumps(sent)
    logged = db.execute("SELECT task, outcome FROM shared.model_calls").fetchall()
    assert logged == [("grade_draft", "ok")]


def test_a_cut_excerpt_flags_the_criterion_that_used_it(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v, truncated=True)
    answer(fake, db, v, run, ANSWER)
    draft_job.draft_version(db, v, run)
    assert drafts(db)[1][:4] == (
        "2",
        "flagged",
        3,
        ["excerpt_truncated", "judgement_not_checked"],
    )


def test_a_judgement_criterion_with_nothing_to_judge_is_not_sent(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)  # no excerpt stored
    answer(fake, db, v, run, {"criteria": [ANSWER["criteria"][0]]})
    draft_job.draft_version(db, v, run)
    assert [row[:4] for row in drafts(db)] == [
        ("1", "ok", 6, []),
        ("2", "unavailable", None, ["no_evidence"]),
        ("3", "unavailable", None, ["checks_not_run"]),
    ]


def test_a_failed_check_is_flagged_for_the_mentor(db: Any, fake: FakeProvider) -> None:
    v = version(db)
    run = checked(db, v, result="fail")
    excerpt(db, v)
    low = json.loads(json.dumps(ANSWER))
    low["criteria"][0]["score"] = 2
    answer(fake, db, v, run, low)
    draft_job.draft_version(db, v, run)
    assert drafts(db)[0][:4] == ("1", "flagged", 2, ["check_failed"])


def test_nothing_draftable_makes_no_call_and_says_why(
    db: Any, fake: FakeProvider
) -> None:
    table = {
        "points_total": 2,
        "criteria": [TABLE["criteria"][2]],
    }  # a sandbox check only
    v = version(db, table)
    assert draft_job.draft_version(db, v, None) == "unavailable"
    assert fake.requests == []
    assert draft_set(db) == (
        "unavailable",
        "no_draftable_criteria",
        "grade_draft/v1",
        False,
    )
    assert [row[:4] for row in drafts(db)] == [
        ("1", "unavailable", None, ["checks_not_run"])
    ]
    assert state(db, v) == "fetched"


# --- when the model does not help -------------------------------------------------------------


def test_invalid_output_after_the_retry_is_an_unavailable_draft_not_a_retry(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, "not json")
    assert draft_job.draft_version(db, v, run) == "unavailable"
    # The library gave up after its retry, so no result names a row: the draft set keeps no call
    # id, and both failed attempts are still logged.
    assert draft_set(db) == (
        "unavailable",
        "model_output_invalid",
        "grade_draft/v1",
        False,
    )
    assert {row[1] for row in drafts(db)} == {"unavailable"}
    outcomes = db.execute(
        "SELECT outcome FROM shared.model_calls ORDER BY attempt"
    ).fetchall()
    assert outcomes == [("invalid_output",), ("invalid_output",)]


def test_a_provider_that_is_down_tries_the_job_again_and_stores_nothing(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    fake.fail_next(model.ProviderUnavailable("down"))
    with pytest.raises(Retry) as raised:
        draft_job.draft_version(db, v, run)
    assert raised.value.code == "model_unavailable"
    assert db.execute("SELECT count(*) FROM grading.draft_set").fetchone() == (0,)


# Each refusal of the spend guard has its own reason, so the mentor is not told that the model log
# is down when the problem is the budget (design section 10). Nothing is stored in any of them.
GUARD_REASONS = [
    (model.BudgetExceeded("cap"), Failed, "budget_exceeded"),
    (model.UnreconciledSpend("unreconciled"), Retry, "spend_unreconciled"),
    (model.CostCeilingUnknown("no prices"), Failed, "cost_ceiling_unknown"),
    # Not a guard refusal of its own: the spend could not be read, so it stays the log reason.
    (model.SpendUnavailable("unreadable"), Retry, "model_log_unavailable"),
    (model.SpendSourceMissing("none"), Retry, "model_log_unavailable"),
]


@pytest.mark.parametrize(("error", "kind", "code"), GUARD_REASONS)
def test_a_spend_guard_refusal_has_its_own_reason_and_stores_nothing(
    db: Any, fake: FakeProvider, error: model.ModelError, kind: type, code: str
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    fake.fail_next(error)
    with pytest.raises(kind) as raised:
        draft_job.draft_version(db, v, run)
    assert raised.value.code == code
    assert db.execute("SELECT count(*) FROM grading.draft_set").fetchone() == (0,)


def test_a_stale_version_is_never_drafted(db: Any, fake: FakeProvider) -> None:
    v = version(db, state="stale")
    assert draft_job.draft_version(db, v, None) == "stale"
    assert fake.requests == [] and draft_set(db) is None


def test_a_second_run_of_the_same_draft_makes_no_second_call(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, ANSWER)
    draft_job.draft_version(db, v, run)
    assert draft_job.draft_version(db, v, run) == "already_drafted"
    assert len(fake.requests) == 1


# --- review on #485: the lease, the check run's owner, the version's state ----------------------


def test_a_job_that_lost_its_lease_before_the_call_makes_none(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    assert draft_job.draft_version(db, v, run, lambda: False) == "lease_lost"
    assert fake.requests == [] and draft_set(db) is None


def test_a_lease_lost_during_the_call_stores_nothing(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, ANSWER)
    asked: list[bool] = []

    def held() -> bool:  # held before the call, lost by the time it is stored
        asked.append(True)
        return len(asked) == 1

    assert draft_job.draft_version(db, v, run, held) == "lease_lost"
    assert len(fake.requests) == 1 and len(asked) == 2
    assert draft_set(db) is None and drafts(db) == [] and state(db, v) == "fetched"


def test_a_version_made_stale_during_the_call_is_not_stored(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, ANSWER)

    def held() -> bool:  # a newer attempt arrives while the model answers
        db.execute(
            "UPDATE grading.submission_version SET state = 'stale' WHERE id = %s", (v,)
        )
        return True

    assert draft_job.draft_version(db, v, run, held) == "stale"
    assert len(fake.requests) == 1 and draft_set(db) is None


def test_a_check_run_of_another_version_is_refused_and_never_sent(
    db: Any, fake: FakeProvider
) -> None:
    v, other = version(db), version(db)
    theirs = checked(db, other)
    excerpt(db, v)
    for run, code in (
        (theirs, "check_run_mismatch"),
        (uuid.uuid4(), "check_run_not_found"),
    ):
        with pytest.raises(Failed) as failed:
            draft_job.draft_version(db, v, run)
        assert failed.value.code == code
    assert fake.requests == [] and draft_set(db) is None


@pytest.mark.parametrize(
    "not_draftable",
    ["drafted", "in_review", "approved", "write_queued", "written", "write_unknown",
     "conflict", "refused"],
)  # fmt: skip
def test_only_a_fetched_or_checked_version_is_drafted(
    db: Any, fake: FakeProvider, not_draftable: str
) -> None:
    v = version(db, state=not_draftable)
    run = checked(db, v)
    with pytest.raises(Failed) as failed:
        draft_job.draft_version(db, v, run)
    assert failed.value.code == "version_not_draftable"
    assert fake.requests == [] and draft_set(db) is None


def test_a_checked_version_is_drafted(db: Any, fake: FakeProvider) -> None:
    v = version(db, state="checked")
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, ANSWER)
    assert draft_job.draft_version(db, v, run) == "drafted"
    assert state(db, v) == "drafted"


# --- when a draft is queued (design §5.3) --------------------------------------------------------


def draft_jobs(db: Any) -> list[str]:
    return [
        key
        for (key,) in db.execute(
            "SELECT idempotency_key FROM grading.job WHERE type = 'draft' ORDER BY created_at"
        ).fetchall()
    ]


def test_a_fetched_version_without_an_http_check_queues_its_draft_at_once(
    db: Any,
) -> None:
    db.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES ('moodle53', 6, 84, 'week-2-project', 'mentor-sub-1')"
    )
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle())
    fetch_course(client, db, "moodle53", 6)
    fetch_course(client, db, "moodle53", 6)  # the same version again: queued once
    (stored,) = db.execute("SELECT id FROM grading.submission_version").fetchone()
    assert draft_jobs(db) == [f"draft:{stored}:none:grade_draft/v1"]


def test_storing_the_http_check_result_queues_the_draft_for_that_check_run(
    db: Any,
) -> None:
    v = version(db)
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", (v,)
    ).fetchone()[0]
    payload = {"check_run": str(run), "demo_url": "https://demo.example.org/",
               "checks": [{"key": "1.1", "arg": "demo_url"}]}  # fmt: skip
    job_id, run_id = uuid.uuid4(), uuid.uuid4()
    db.execute(
        "INSERT INTO grading.job (id, run_id, type, site_id, moodle_course_id, version_id, "
        "payload, status, attempts, max_attempts, lease_owner, lease_expires_at, "
        "idempotency_key, started_at) VALUES (%s, %s, 'http_check', 'moodle53', 6, %s, "
        "%s::jsonb, 'running', 1, 5, 'w', now() + interval '1 minute', %s, now())",
        (job_id, run_id, v, json.dumps(payload), f"http_check:{uuid.uuid4()}"),
    )
    job = Job(job_id, run_id, "http_check", "moodle53", 6, v, payload,
              "running", 1, 5, "w", None)  # fmt: skip
    handler = http_check_handler(
        lambda: psycopg.connect(URL, autocommit=True),  # type: ignore[union-attr]
        lambda url: HttpOkResult("pass", None, 200, 12),
    )
    handler(JobContext(job, threading.Event()))
    assert draft_jobs(db) == [f"draft:{v}:{run}:grade_draft/v1"]


@pytest.mark.parametrize(
    ("expires", "owner"), [("-1 second", "w"), ("1 minute", "another-worker")]
)
def test_an_http_check_whose_database_lease_is_gone_stores_and_queues_nothing(
    db: Any, expires: str, owner: str
) -> None:
    """Review on #489: the lease expired or was reassigned while `lease_lost` stayed unset."""
    v = version(db)
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", (v,)
    ).fetchone()[0]
    payload = {"check_run": str(run), "demo_url": "https://demo.example.org/",
               "checks": [{"key": "1.1", "arg": "demo_url"}]}  # fmt: skip
    job_id, run_id = db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "status, attempts, max_attempts, lease_owner, lease_expires_at, idempotency_key, "
        "started_at) VALUES (gen_random_uuid(), 'http_check', 'moodle53', 6, %s, %s::jsonb, "
        "'running', 1, 5, %s, now() + %s::interval, %s, now()) RETURNING id, run_id",
        (v, json.dumps(payload), owner, expires, f"http_check:{uuid.uuid4()}"),
    ).fetchone()
    job = Job(job_id, run_id, "http_check", "moodle53", 6, v, payload,
              "running", 1, 5, "w", None)  # fmt: skip
    handler = http_check_handler(
        lambda: psycopg.connect(URL, autocommit=True),  # type: ignore[union-attr]
        lambda url: HttpOkResult("pass", None, 200, 12),
    )
    handler(JobContext(job, threading.Event()))
    stored = db.execute("SELECT count(*) FROM grading.submission_check").fetchone()
    assert stored == (0,) and draft_jobs(db) == []


# --- the worker command -----------------------------------------------------------------------


def run_worker(*args: str, env: dict[str, str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stop = threading.Event()
    stop.set()
    code = worker_main(["draft", *args], environ=env, out=out, err=err, stop=stop)
    return code, out.getvalue(), err.getvalue()


def test_check_tests_the_model_settings_and_call_log_and_calls_no_model(
    db: Any,
) -> None:
    base = {"GRADING_DATABASE_URL": URL}
    code, out, _ = run_worker("--check", env={**base, "MODEL_PROVIDER": "local"})
    assert (
        code == 0 and "MODEL_PROVIDER is local" in out and "No model was called" in out
    )
    code, _, err = run_worker("--check", env={**base, "MODEL_PROVIDER": "fake"})
    assert code == 1 and "MODEL_PROVIDER" in err


# --- the runner's handler -----------------------------------------------------------------------


def held_job(
    db: Any, version_id: uuid.UUID, payload: dict[str, Any], expires: str = "1 minute"
) -> Job:
    """A `draft` job leased to worker "w" in grading.job, as the runner's claim leaves it."""
    job_id, run_id = db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "status, attempts, max_attempts, lease_owner, lease_expires_at, idempotency_key, "
        "started_at) VALUES (gen_random_uuid(), 'draft', 'moodle53', 6, %s, %s::jsonb, 'running', "
        "1, 5, 'w', now() + %s::interval, %s, now()) RETURNING id, run_id",
        (version_id, json.dumps(payload), expires, f"draft:{uuid.uuid4()}"),
    ).fetchone()
    return Job(job_id, run_id, "draft", "moodle53", 6, version_id, payload,
               "running", 1, 5, "w", None)  # fmt: skip


def draft_job_for(version_id: uuid.UUID | None, payload: dict[str, Any]) -> Job:
    return Job(uuid.uuid4(), uuid.uuid4(), "draft", "moodle53", 6, version_id, payload,
               "running", 1, 5, "w", None)  # fmt: skip


@pytest.mark.parametrize(
    ("with_version", "payload"),
    [(False, {"check_run": None}), (True, {"check_run": "not-a-uuid"})],
)
def test_the_handler_fails_a_job_with_a_bad_payload_before_connecting(
    with_version: bool, payload: dict[str, Any]
) -> None:
    def connect() -> Any:
        raise AssertionError("no connection for a bad payload")

    job = draft_job_for(uuid.uuid4() if with_version else None, payload)
    with pytest.raises(Failed) as failed:
        draft_job.draft_handler(connect)(JobContext(job, threading.Event()))
    assert failed.value.code == "bad_payload"


def test_the_handler_drafts_the_version_on_its_own_connection(
    db: Any, fake: FakeProvider
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    answer(fake, db, v, run, ANSWER)
    opened: list[Any] = []

    def connect() -> Any:
        opened.append(psycopg.connect(URL, autocommit=True))  # type: ignore[union-attr]
        return opened[-1]

    job = held_job(db, v, {"check_run": str(run)})
    draft_job.draft_handler(connect)(JobContext(job, threading.Event()))
    assert draft_set(db)[0] == "ok"
    assert len(opened) == 1 and opened[0].closed


@pytest.mark.parametrize("how", ["keeper_event", "expired_in_the_database"])
def test_the_handler_of_a_job_without_its_lease_makes_no_call(
    db: Any, fake: FakeProvider, how: str
) -> None:
    v = version(db)
    run = checked(db, v)
    excerpt(db, v)
    lost = threading.Event()
    if how == "keeper_event":
        lost.set()
    expires = "-1 second" if how == "expired_in_the_database" else "1 minute"
    job = held_job(db, v, {"check_run": str(run)}, expires)

    def connect() -> Any:
        return psycopg.connect(URL, autocommit=True)  # type: ignore[union-attr]

    draft_job.draft_handler(connect)(JobContext(job, lost))
    assert fake.requests == [] and draft_set(db) is None


def test_the_draft_time_limit_covers_the_librarys_two_attempts() -> None:
    assert MAX_ATTEMPTS * DEFAULT_TIMEOUT_S < draft_job.DRAFT_MAX_RUN_S

"""A `check` job from the planner to the stored result, on PostgreSQL 16 (FR-G-02, FR-G-04; design 5.3, 9.2.2).

The path under test: the planner's payload goes through the real queue, the sandbox role claims it and
sees the same payload, the fixed-helpers step answers it, and `grading.sandbox_submit` accepts exactly
what that step returns. Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database. Test data
only; no program from a repository is run (the helpers read a made-up folder).
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from grading.check_config import parse_check_config
from grading.jobs.check_job import check_request, plan_checks, store_not_run
from grading.jobs.queue import JobQueue, QueueSettings
from grading.sandbox.fixed_helpers import FixedSettings, run_fixed_helpers
from grading.similarity.code_fingerprint import code_method_version
from grading.similarity.fingerprint import Method
from test_grading_sandbox_claim_postgres import (
    URL,
    VERSION,
    _claim,
    database,
    db,
    sandbox,
)
from test_sandbox_fixed_helpers import Fake
from test_similarity_code_fingerprint import LIBRARY, write

__all__ = ["database", "db", "sandbox"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

CONFIG = parse_check_config(
    "schema: learnops.checks/v1\nimage: python312\n"
    'commands:\n  tests: {argv: ["python", "-m", "pytest"], timeout_s: 60}\n'
    'starter_hashes: ["' + "cd" * 32 + '"]\n'
)
README = "# Setup\n\nRun it.\n\n## Usage\n\nCall it.\n"
FIXED = [
    ("1.1", "repo_file", "README.md"),
    ("1.2", "readme_sections", "Setup,Usage"),
    ("2.1", "word_count", "5"),
]
SETTINGS = FixedSettings(folder="/work/repo", k=7, window=4, excerpt_chars=4000)


def submit(
    sandbox: Any,
    job: Any,
    token: Any,
    outcome: Any,
    extra: tuple[dict[str, Any], ...] = (),
) -> str:
    """What the worker does with the fixed step's answer. An absent README is SQL NULL: a JSON `null`
    is a value the function refuses (bad_readme)."""

    def jsonb(value: Any) -> str | None:
        return None if value is None else json.dumps(value)

    return str(
        sandbox.execute(
            "SELECT grading.sandbox_submit(%s, %s, %s::jsonb, 'ok', %s::jsonb, %s::jsonb)",
            [
                job,
                token,
                json.dumps([*outcome.results, *extra]),
                jsonb(outcome.readme),
                jsonb(outcome.fingerprint),
            ],
        ).fetchone()[0]
    )


@pytest.fixture(autouse=True)
def clean(db: Any) -> Any:
    def wipe() -> None:
        for table in (
            "grading.submission_check",
            "grading.similarity_fingerprint",
            "grading.submission_excerpt",
            "grading.check_run",
        ):
            db.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
        db.execute("DELETE FROM grading.job")

    wipe()
    yield db
    wipe()


def queued(
    db: Any, checks: list[tuple[str, str, str | None]]
) -> tuple[uuid.UUID, dict[str, Any]]:
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", [VERSION]
    ).fetchone()[0]
    plan = plan_checks(
        checks,
        CONFIG,
        check_run=run,
        repo_url="https://git.example.test/a/b",
        repo_reason=None,
        word_count=30,
    )
    assert plan is not None and plan.payload is not None
    request = check_request(uuid.uuid4(), "moodle53", 6, VERSION, run, plan.payload)
    JobQueue(db, QueueSettings()).enqueue(request)
    return run, plan.payload


def test_the_sandbox_role_claims_the_payload_the_planner_made(
    sandbox: Any, db: Any
) -> None:
    _, payload = queued(db, FIXED)
    job, token, claimed, lease = _claim(sandbox)
    assert claimed == json.loads(
        json.dumps(payload)
    )  # nothing lost or added on the way
    assert claimed["image"] == "python312" and claimed["starter_hashes"] == ["cd" * 32]


def test_what_the_fixed_step_returns_is_what_submit_accepts(
    sandbox: Any, db: Any, tmp_path: Path
) -> None:
    run, _ = queued(db, FIXED)
    job, token, payload, _ = _claim(sandbox)
    folder = write(tmp_path / "r", {"README.md": README, "lib.py": LIBRARY})
    outcome = run_fixed_helpers(
        Fake(folder),
        payload["checks"],
        word_count=payload["word_count"],
        settings=SETTINGS,
        starter_hashes=payload["starter_hashes"],
    )
    assert outcome.pending == ()
    assert submit(sandbox, job, token, outcome) == "ok"
    rows = db.execute(
        "SELECT check_key, check_name, check_arg, result FROM grading.submission_check "
        "WHERE check_run_id = %s ORDER BY check_key",
        [run],
    ).fetchall()
    assert rows == [
        ("1.1", "repo_file", "README.md", "pass"),
        ("1.2", "readme_sections", "Setup,Usage", "pass"),
        ("2.1", "word_count", "5", "pass"),
    ]
    stored = db.execute(
        "SELECT method_version, status FROM grading.similarity_fingerprint"
    ).fetchall()
    assert stored == [(code_method_version(Method(7, 4)), "ok")]


def test_failures_and_not_checked_are_stored_as_they_are(
    sandbox: Any, db: Any, tmp_path: Path
) -> None:
    run, _ = queued(db, FIXED)
    job, token, payload, _ = _claim(sandbox)
    folder = write(
        tmp_path / "r", {".git/config": "x\n"}
    )  # no README, nothing to fingerprint
    outcome = run_fixed_helpers(
        Fake(folder),
        payload["checks"],
        word_count=2,
        settings=SETTINGS,
        starter_hashes=[],
    )
    assert submit(sandbox, job, token, outcome) == "ok"
    rows = dict(
        db.execute(
            "SELECT check_key, result || ':' || reason_code FROM grading.submission_check "
            "WHERE check_run_id = %s",
            [run],
        ).fetchall()
    )
    assert rows == {
        "1.1": "fail:file_missing",
        "1.2": "fail:sections_missing",
        "2.1": "fail:too_few_words",
    }
    assert db.execute(
        "SELECT status FROM grading.similarity_fingerprint"
    ).fetchall() == [("not_checked",)]


def test_a_command_check_needs_a_result_so_the_fixed_step_alone_is_refused(
    sandbox: Any, db: Any, tmp_path: Path
) -> None:
    queued(db, [*FIXED, ("3.1", "command", "tests")])
    job, token, payload, _ = _claim(sandbox)
    folder = write(tmp_path / "r", {"README.md": README, "lib.py": LIBRARY})
    outcome = run_fixed_helpers(
        Fake(folder),
        payload["checks"],
        word_count=30,
        settings=SETTINGS,
        starter_hashes=[],
    )
    assert outcome.pending == ("3.1",)
    # the function answers with the reason, and stores nothing, when a listed key has no result
    assert submit(sandbox, job, token, outcome) == "wrong_checks"
    assert (
        db.execute("SELECT count(*) FROM grading.submission_check").fetchone()[0] == 0
    )
    command = {"key": "3.1", "result": "pass", "evidence": "ok", "duration_ms": 5}
    assert submit(sandbox, job, token, outcome, (command,)) == "ok"


def test_the_same_run_queued_twice_is_one_job(db: Any) -> None:
    run, payload = queued(db, FIXED)
    request = check_request(uuid.uuid4(), "moodle53", 6, VERSION, run, payload)
    JobQueue(db, QueueSettings()).enqueue(request)
    assert (
        db.execute("SELECT count(*) FROM grading.job WHERE type = 'check'").fetchone()[
            0
        ]
        == 1
    )


def test_unrun_checks_are_stored_in_the_table_the_draft_reads(db: Any) -> None:
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", [VERSION]
    ).fetchone()[0]
    plan = plan_checks(
        [*FIXED, ("3.1", "command", "tests")],
        CONFIG,
        check_run=run,
        repo_url=None,
        repo_reason="field_repeated",
        word_count=30,
    )
    assert plan is not None and plan.payload is None
    store_not_run(db, run, plan.not_run)
    rows = db.execute(
        "SELECT check_key, check_name, result, reason_code, learner_originated, duration_ms "
        "FROM grading.submission_check WHERE check_run_id = %s ORDER BY check_key",
        [run],
    ).fetchall()
    assert rows == [
        (key, name, "fail", "field_repeated", False, 0)
        for key, name in [
            ("1.1", "repo_file"),
            ("1.2", "readme_sections"),
            ("2.1", "word_count"),
            ("3.1", "command"),
        ]
    ]

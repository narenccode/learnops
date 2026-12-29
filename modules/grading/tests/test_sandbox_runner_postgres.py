"""The worker against the real database functions, as the sandbox role (design 9.2.6; T54 in part).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed.
"""

from __future__ import annotations

from typing import Any

import pytest

from grading.sandbox.database import SandboxDatabase
from grading.sandbox.runner import run_once
from test_grading_sandbox_claim_postgres import URL, database, db, sandbox
from test_grading_sandbox_submit_postgres import _count
from test_sandbox_runner import CHECKS, PAYLOAD, SETTINGS, FakeBackend

__all__ = ["database", "db", "sandbox"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def queued(db: Any) -> Any:
    import json
    import uuid

    from test_grading_sandbox_claim_postgres import VERSION

    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", [VERSION]
    ).fetchone()[0]
    db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "max_attempts, idempotency_key) VALUES (%s, 'check', 'moodle53', 6, %s, %s::jsonb, 3, %s)",
        [
            uuid.uuid4(),
            VERSION,
            json.dumps({**PAYLOAD, "check_run": str(run)}),
            f"check:{run}",
        ],
    )
    yield
    for table in ("submission_check", "submission_excerpt", "job", "check_run"):
        db.execute(f"DELETE FROM grading.{table}")  # noqa: S608 - fixed names


def test_a_queued_job_ends_done_with_one_row_per_check(
    db: Any, sandbox: Any, queued: Any
) -> None:
    assert run_once(SandboxDatabase(sandbox), FakeBackend(), SETTINGS) == "ok"
    assert _count(db, "grading.submission_check") == len(CHECKS)
    assert _count(db, "grading.submission_excerpt") == 1
    assert db.execute("SELECT status FROM grading.job").fetchone()[0] == "done"

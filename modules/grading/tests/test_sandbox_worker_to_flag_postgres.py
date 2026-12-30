"""From the worker to a code flag, on PostgreSQL 16 (FR-G-02, FR-G-04; design 3.1, 9.2.2, 9.2.6).

The worker claims a check job, runs the fixed helpers and submits the result; the similarity job then compares
the stored fingerprints. The other tests cover each end: `test_sandbox_runner_postgres.py` stops at "one row per
check" with a helper that prints nothing usable, and `test_code_similarity_postgres.py` starts from a fingerprint
the test submits itself. This one joins them: the real fingerprint helper's document goes through `run_once`
(claim, fixed helpers, submit) into `grading.similarity_fingerprint`, and the cohort comparison flags a renamed
copy. Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database. Test data only: made-up programs, a
fake container backend, nothing is cloned or run.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from grading.sandbox.database import SandboxDatabase
from grading.sandbox.backend import ExecResult
from grading.sandbox.fingerprint_helper import fingerprint_document
from grading.sandbox.runner import run_once
from grading.similarity.fingerprint import Method
from test_code_similarity_postgres import (
    CODE_METHOD,
    COURSE,
    RENAMED,
    SITE,
    clean,
    compare,
    flags,
    new_version,
)
from test_grading_sandbox_claim_postgres import URL, database, db, sandbox
from test_sandbox_runner import PAYLOAD, SETTINGS, FakeBackend
from test_similarity_code_fingerprint import LIBRARY, WEATHER, write

__all__ = ["clean", "database", "db", "sandbox"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

CHECKS = [
    {"key": "1.1", "name": "repo_clone", "arg": None},
    {"key": "1.2", "name": "repo_file", "arg": "lib.py"},
]
PRINT_HELPER = "grading.sandbox.fingerprint_helper"


class RealPrintBackend(FakeBackend):
    """The fake containers, except that the fingerprint helper really runs on a made-up repository."""

    def __init__(self, folder: Path | None, **changes: Any) -> None:
        super().__init__(**changes)
        self.folder = folder

    def run(self, job_id: str, argv: Any, **options: Any) -> ExecResult:
        if PRINT_HELPER not in argv:
            return super().run(job_id, argv, **options)
        self.calls.append("fingerprint")
        if self.folder is None:
            return ExecResult(1, "not json")  # a helper that printed nothing usable
        code, document = fingerprint_document(
            self.folder,
            Method(SETTINGS.similarity_k, SETTINGS.similarity_window),
            frozenset(),
        )
        return ExecResult(code, json.dumps(document))


def queue(db: Any, learner: int) -> uuid.UUID:
    """A version and its queued check job, as the fetch worker leaves them."""
    version = new_version(db, learner)
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", [version]
    ).fetchone()[0]
    payload = {**PAYLOAD, "check_run": str(run), "checks": CHECKS}
    db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "max_attempts, idempotency_key) VALUES (%s, 'check', %s, %s, %s, %s::jsonb, 3, %s)",
        [uuid.uuid4(), SITE, COURSE, version, json.dumps(payload), f"check:{run}"],
    )
    return version


def work(
    db: Any, sandbox: Any, tmp_path: Path, learner: int, files: dict[str, str] | None
) -> uuid.UUID:
    """One learner's job through the worker; `files` is the repository, or None for a helper that fails."""
    version = queue(db, learner)
    folder = write(tmp_path / uuid.uuid4().hex, files) if files is not None else None
    assert (
        run_once(SandboxDatabase(sandbox), RealPrintBackend(folder), SETTINGS) == "ok"
    )
    return version


def stored(db: Any, version: uuid.UUID) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT kind, method_version, status FROM grading.similarity_fingerprint WHERE version_id = %s",
        [version],
    ).fetchall()


def test_the_workers_result_stores_a_code_fingerprint_under_the_code_method(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    version = work(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    assert stored(db, version) == [("code", CODE_METHOD, "ok")]
    assert db.execute("SELECT status FROM grading.job").fetchone()[0] == "done"


def test_a_renamed_copy_is_flagged_after_two_jobs_and_an_unrelated_repository_is_not(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    original = work(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    copy = work(db, sandbox, tmp_path, 32, {"lib.py": RENAMED})
    other = work(db, sandbox, tmp_path, 33, {"lib.py": WEATHER})
    outcome = compare(db)
    assert outcome.compared["code"] == 3 and outcome.stored == 1
    (row,) = flags(db)
    assert (row[0], row[1]) == tuple(sorted([original, copy]))
    assert row[2] == "code" and row[3] >= 0.9
    assert other not in row[:2]


def test_a_job_whose_helper_gave_no_fingerprint_is_not_checked_and_never_clean(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    broken = work(db, sandbox, tmp_path, 31, None)
    copy = work(db, sandbox, tmp_path, 32, {"lib.py": LIBRARY})
    work(db, sandbox, tmp_path, 33, {"lib.py": RENAMED})
    assert stored(db, broken) == [("code", CODE_METHOD, "not_checked")]
    outcome = compare(db)
    assert (
        outcome.compared["code"] == 2
    )  # the repository with no fingerprint is left out of the cohort
    assert all(broken not in row[:2] for row in flags(db))
    assert any(copy in row[:2] for row in flags(db))

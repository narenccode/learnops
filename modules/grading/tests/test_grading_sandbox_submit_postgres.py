"""The sandbox host's submit function on PostgreSQL 16 (design §9.2.6; test T54 in part).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from test_grading_sandbox_claim_postgres import (  # the same database, role and helpers
    URL,
    VERSION,
    _claim,
    database,
    db,
    sandbox,
)

__all__ = ["database", "db", "sandbox"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
CHECKS = [
    {"key": "1.1", "name": "repo_file", "arg": "README.md"},
    {"key": "1.2", "name": "command", "arg": "tests"},
]
GOOD = [
    {"key": "1.1", "result": "pass", "evidence": "found", "duration_ms": 3},
    {
        "key": "1.2",
        "result": "fail",
        "reason_code": "exit_1",
        "evidence": "1 failed",
        "duration_ms": 90,
    },
]
STORED = (
    "grading.submission_check",
    "grading.submission_excerpt",
    "grading.similarity_fingerprint",
)


@pytest.fixture
def held(db: Any, sandbox: Any) -> Any:
    """A claimed check job: (job id, token)."""
    for table in (*STORED, "grading.check_run"):
        db.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", [VERSION]
    ).fetchone()[0]
    payload = {
        "check_run": str(run),
        "repo_url": "https://learner@Git.Example.test/learner/repo",
        "checks": CHECKS,
    }
    db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "max_attempts, idempotency_key) VALUES (%s, 'check', 'moodle53', 6, %s, %s::jsonb, 3, %s)",
        [uuid.uuid4(), VERSION, json.dumps(payload), f"check:{uuid.uuid4()}"],
    )
    job, token, _, _ = _claim(sandbox)
    yield job, token
    for table in (*STORED, "grading.check_run"):
        if table == "grading.check_run":
            db.execute("DELETE FROM grading.job")
        db.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names


def _submit(
    conn: Any,
    held: Any,
    results: Any = GOOD,
    outcome: str = "ok",
    readme: Any = None,
    fingerprint: Any = None,
) -> str:
    row = conn.execute(
        "SELECT grading.sandbox_submit(%s, %s, %s::jsonb, %s, %s::jsonb, %s::jsonb)",
        [
            held[0],
            held[1],
            json.dumps(results),
            outcome,
            None if readme is None else json.dumps(readme),
            None if fingerprint is None else json.dumps(fingerprint),
        ],
    ).fetchone()
    return str(row[0])


def _count(db: Any, table: str) -> int:
    return int(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])  # noqa: S608


def test_results_are_stored_once_and_the_job_is_done(
    db: Any, sandbox: Any, held: Any
) -> None:
    readme = {"text": "# Setup", "truncated": False}
    fingerprint = {"method_version": "v1", "status": "ok", "value": {"marks": []}}

    assert _submit(sandbox, held, readme=readme, fingerprint=fingerprint) == "ok"

    rows = db.execute(
        "SELECT check_key, check_name, check_arg, result, reason_code, learner_originated "
        "FROM grading.submission_check ORDER BY check_key"
    ).fetchall()
    assert rows == [
        ("1.1", "repo_file", "README.md", "pass", None, True),
        ("1.2", "command", "tests", "fail", "exit_1", True),
    ]
    assert db.execute(
        "SELECT source, text FROM grading.submission_excerpt"
    ).fetchall() == [("readme", "# Setup")]
    assert db.execute("SELECT kind FROM grading.similarity_fingerprint").fetchall() == [
        ("code",)
    ]
    assert db.execute("SELECT status FROM grading.job").fetchone() == ("done",)
    action, ids = db.execute(
        "SELECT action, object_ids FROM shared.audit_log"
    ).fetchone()
    assert action == "sandbox.clone"
    assert ids == {"job": str(held[0]), "host": "git.example.test", "outcome": "ok"}
    assert _submit(sandbox, held) == "lease_not_held"


def _changed(**values: Any) -> list[dict[str, Any]]:
    return [{**GOOD[0], **values}, GOOD[1]]


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        ({"results": GOOD[:1]}, "wrong_checks"),
        ({"results": [GOOD[0], GOOD[0]]}, "wrong_checks"),
        ({"results": [*GOOD, GOOD[0]]}, "wrong_checks"),
        ({"results": _changed(key="9.9")}, "wrong_checks"),
        ({"results": {"key": "1.1"}}, "wrong_checks"),
        ({"results": _changed(result="maybe")}, "bad_result"),
        ({"results": _changed(reason_code="x")}, "bad_result"),
        ({"results": _changed(evidence="x" * 501)}, "bad_result"),
        ({"results": _changed(duration_ms="3")}, "bad_result"),
        ({"results": _changed(duration_ms=-1)}, "bad_result"),
        ({"results": ["1.1", "1.2"]}, "bad_result"),
        ({"outcome": "https://git.example.test/x"}, "bad_clone_outcome"),
        ({"readme": {"text": "x" * 4001, "truncated": True}}, "bad_readme"),
        ({"readme": {"text": "x"}}, "bad_readme"),
        ({"fingerprint": {"method_version": "v1", "status": "ok"}}, "bad_fingerprint"),
        (
            {
                "fingerprint": {
                    "method_version": "v1",
                    "status": "not_checked",
                    "value": {"a": 1},
                }
            },
            "bad_fingerprint",
        ),
    ],
)
def test_a_wrong_call_stores_nothing_and_is_audited(
    db: Any, sandbox: Any, held: Any, arguments: dict[str, Any], reason: str
) -> None:
    assert _submit(sandbox, held, **arguments) == reason

    assert [_count(db, table) for table in STORED] == [0, 0, 0]
    assert db.execute("SELECT status FROM grading.job").fetchone() == ("running",)
    assert db.execute(
        "SELECT action, object_ids ->> 'reason' FROM shared.audit_log"
    ).fetchall() == [("sandbox.submit_refused", reason)]


@pytest.mark.parametrize("break_it", ["token", "expired"])
def test_only_the_holder_of_a_live_lease_can_submit(
    db: Any, sandbox: Any, held: Any, break_it: str
) -> None:
    job, token = held
    if break_it == "token":
        token = uuid.uuid4()
    else:
        db.execute(
            "UPDATE grading.job SET lease_expires_at = now() - interval '1 second'"
        )

    assert _submit(sandbox, (job, token)) == "lease_not_held"
    assert _count(db, "grading.submission_check") == 0


def test_a_check_run_of_another_job_is_refused(
    db: Any, sandbox: Any, held: Any
) -> None:
    db.execute(
        "UPDATE grading.job SET payload = jsonb_set(payload, '{check_run}', to_jsonb(%s::text))",
        [str(uuid.uuid4())],
    )

    assert _submit(sandbox, held) == "bad_payload"


README = {"text": "# Setup", "truncated": False}
FINGERPRINT = {"method_version": "v1", "status": "ok", "value": {"marks": []}}


def _store_first(db: Any, table: str, changed: bool) -> None:
    """A row that is already there when the host submits, equal to it or not."""
    if table == "grading.submission_check":
        db.execute(
            "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, "
            "result, evidence, learner_originated, duration_ms) "
            "SELECT id, '1.1', 'repo_file', 'README.md', 'pass', %s, true, 3 FROM grading.check_run",
            ["older" if changed else "found"],
        )
    elif table == "grading.submission_excerpt":
        db.execute(
            "INSERT INTO grading.submission_excerpt (version_id, source, text, expires_at) "
            "VALUES (%s, 'readme', %s, now() + interval '1 day')",
            [VERSION, "# Older" if changed else README["text"]],
        )
    else:
        db.execute(
            "INSERT INTO grading.similarity_fingerprint "
            "(version_id, kind, method_version, fingerprint, status) "
            "VALUES (%s, 'code', 'v1', %s::jsonb, 'ok')",
            [VERSION, json.dumps({"marks": [1] if changed else []})],
        )


@pytest.mark.parametrize("table", STORED)
def test_a_different_row_already_there_refuses_the_whole_call(
    db: Any, sandbox: Any, held: Any, table: str
) -> None:
    _store_first(db, table, changed=True)

    assert _submit(sandbox, held, readme=README, fingerprint=FINGERPRINT) == "conflict"

    assert [_count(db, name) for name in STORED] == [
        int(name == table) for name in STORED
    ]
    assert db.execute("SELECT status FROM grading.job").fetchone() == ("running",)
    assert db.execute(
        "SELECT action, object_ids ->> 'reason' FROM shared.audit_log"
    ).fetchall() == [("sandbox.submit_refused", "conflict")]


@pytest.mark.parametrize("table", STORED)
def test_the_same_row_already_there_is_accepted(
    db: Any, sandbox: Any, held: Any, table: str
) -> None:
    _store_first(db, table, changed=False)

    assert _submit(sandbox, held, readme=README, fingerprint=FINGERPRINT) == "ok"

    assert [_count(db, name) for name in STORED] == [2, 1, 1]
    assert db.execute("SELECT status FROM grading.job").fetchone() == ("done",)

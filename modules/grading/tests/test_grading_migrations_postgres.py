"""Live checks of the grading migrations on PostgreSQL 16 (design §5.2, §5.3; PRD OPS-07).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
migrations are applied with the shared runner (libs/db_migrate), as `python -m db_migrate up` does,
and reverted with its `down grading`; they refuse to run on a database that is not empty.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def _grading_migrations() -> list[Any]:
    from db_migrate.discovery import discover

    return [m for m in discover(ROOT) if m.area == "grading"]


def _up(conn: Any) -> None:
    for migration in _grading_migrations():
        with conn.transaction():  # one transaction per migration, as the runner does
            conn.execute(migration.up_sql)


def _down(conn: Any) -> None:
    for migration in reversed(_grading_migrations()):
        with conn.transaction():
            conn.execute(migration.down_sql)


def _schema_exists(conn: Any) -> bool:
    row = conn.execute(
        "SELECT count(*) FROM pg_namespace WHERE nspname = 'grading'"
    ).fetchone()
    return bool(row[0])


@pytest.fixture(scope="module")
def conn() -> Iterator[Any]:
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as connection:
        tables = connection.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0] or _schema_exists(connection):
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        _up(connection)
        yield connection
        if _schema_exists(connection):
            _down(connection)


def _snapshot(conn: Any, idnumber: str = "week-2-project") -> uuid.UUID:
    row = conn.execute(
        "INSERT INTO grading.marking_table_snapshot "
        "(site_id, moodle_course_id, assignment_idnumber, table_hash, parsed) "
        "VALUES ('moodle53', 6, %s, %s, '{}'::jsonb) RETURNING id",
        [idnumber, uuid.uuid4().hex * 2],
    ).fetchone()
    return row[0]


def _version(conn: Any, **change: Any) -> uuid.UUID:
    """A submission version, with a new marking-table snapshot of the same assignment."""
    values: dict[str, Any] = {
        "site_id": "moodle53",
        "moodle_course_id": 6,
        "assignment_idnumber": "week-2-project",
        "learner_ref": 21,
        "version_key": f"0:{uuid.uuid4().int % 10**10}",
        "moodle_snapshot": "{}",
    } | change
    if "marking_table_snapshot_id" not in values:
        values["marking_table_snapshot_id"] = _snapshot(
            conn, values["assignment_idnumber"]
        )
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO grading.submission_version ({columns}) VALUES ({marks}) RETURNING id",
        list(values.values()),
    ).fetchone()
    return row[0]


def _job(conn: Any, **change: Any) -> uuid.UUID:
    values: dict[str, Any] = {
        "run_id": uuid.uuid4(),
        "type": "fetch",
        "site_id": "moodle53",
        "moodle_course_id": 6,
        "max_attempts": 5,
        "idempotency_key": f"fetch:moodle53:6:84:{uuid.uuid4()}",
    } | change
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO grading.job ({columns}) VALUES ({marks}) RETURNING id",
        list(values.values()),
    ).fetchone()
    return row[0]


def _refused(conn: Any, constraint: str, **change: Any) -> None:
    """The insert is refused, and by `constraint`: a case refused by another rule tests nothing."""
    with pytest.raises(psycopg.errors.IntegrityError) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _job(conn, **change)
    assert raised.value.diag.constraint_name == constraint


def test_a_fetch_job_is_queued_with_the_defaults(conn: Any) -> None:
    job = _job(conn)
    status, attempts, payload = conn.execute(
        "SELECT status, attempts, payload FROM grading.job WHERE id = %s", [job]
    ).fetchone()
    assert (status, attempts, payload) == ("queued", 0, {})


def test_queuing_the_same_key_twice_is_refused(conn: Any) -> None:
    key = f"fetch:moodle53:6:84:{uuid.uuid4()}"
    _job(conn, idempotency_key=key)
    _refused(conn, "job_idempotency_key_key", idempotency_key=key)


@pytest.mark.parametrize(
    ("constraint", "change"),
    [
        ("job_type_check", {"type": "grade", "idempotency_key": "grade:moodle53:6"}),
        ("job_status_check", {"status": "waiting"}),
        # The key must name its own type.
        ("job_key_names_its_type", {"idempotency_key": "check:moodle53:6"}),
        (
            "job_write_runs_once",
            {
                "type": "write",
                "max_attempts": 2,
                "version_id": uuid.uuid4(),
                "idempotency_key": "write:v:e",
            },
        ),
        ("job_attempts_check", {"attempts": -1}),
        ("job_attempts_check", {"max_attempts": 0}),
        ("job_lease_whole", {"lease_owner": "fetch-1"}),  # an owner, no expiry
        ("job_running_has_lease", {"status": "running"}),
        ("job_version_by_type", {"version_id": uuid.uuid4()}),  # a fetch has none
        ("job_version_by_type", {"type": "check", "idempotency_key": "check:v:r"}),
        (
            "job_payload_object",
            {"payload": psycopg.types.json.Jsonb([1]) if psycopg else None},
        ),
        ("job_finished_when_ended", {"status": "done"}),  # no finished_at
        ("job_site_id_check", {"site_id": ""}),
        ("job_moodle_course_id_check", {"moodle_course_id": 0}),
    ],
)
def test_the_design_rules_refuse_a_bad_job(
    conn: Any, constraint: str, change: dict[str, Any]
) -> None:
    _refused(conn, constraint, **change)


def test_a_write_job_runs_once_and_a_running_job_holds_a_lease(conn: Any) -> None:
    _job(
        conn,
        type="write",
        max_attempts=1,
        version_id=_version(conn),
        idempotency_key=f"write:{uuid.uuid4()}:{uuid.uuid4()}",
        status="running",
        lease_owner="write-1",
        lease_expires_at="2026-12-14T17:00:00Z",
    )


def test_a_second_claim_of_a_write_job_is_refused(conn: Any) -> None:
    """Review on #404: a write running with an expired lease was returned by the claim query of
    design §5.3 and taking it again was accepted (attempts 2, max_attempts 1). B4 R8, R11."""
    job = _job(
        conn,
        type="write",
        max_attempts=1,
        attempts=1,
        version_id=_version(conn),
        idempotency_key=f"write:{uuid.uuid4()}:{uuid.uuid4()}",
        status="running",
        lease_owner="write-1",
        lease_expires_at="2000-01-01T00:00:00Z",
    )
    with pytest.raises(psycopg.errors.CheckViolation) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            conn.execute(
                "UPDATE grading.job SET attempts = attempts + 1, lease_owner = 'write-2', "
                "lease_expires_at = now() + interval '2 minutes' WHERE id = %s",
                [job],
            )
    assert raised.value.diag.constraint_name == "job_write_single_attempt"


def test_the_claim_query_of_design_5_3_skips_a_locked_job(conn: Any) -> None:
    first = _job(conn, run_after="2000-01-01T00:00:00Z")
    claim = (
        "SELECT id FROM grading.job WHERE (status = 'queued' AND run_after <= now()) "
        "OR (status = 'running' AND lease_expires_at < now()) "
        "ORDER BY run_after LIMIT 1 FOR UPDATE SKIP LOCKED"
    )
    with conn.transaction():
        assert conn.execute(claim).fetchone()[0] == first
        with psycopg.connect(URL, autocommit=True) as other:  # type: ignore[union-attr]
            with other.transaction():
                taken = other.execute(claim).fetchone()
                assert taken is None or taken[0] != first


def test_a_heartbeat_is_one_row_per_worker_and_host(conn: Any) -> None:
    conn.execute(
        "INSERT INTO grading.worker_heartbeat (worker, host) VALUES ('fetch', 'tools-1')"
    )
    with pytest.raises(psycopg.errors.UniqueViolation):  # type: ignore[union-attr]
        with conn.transaction():
            conn.execute(
                "INSERT INTO grading.worker_heartbeat (worker, host) "
                "VALUES ('fetch', 'tools-1')"
            )


def test_down_removes_the_schema_and_up_applies_again(conn: Any) -> None:
    # The down scripts drop the tables with their rows; approval events could not be deleted
    # row by row anyway (the append-only trigger), so nothing is emptied first.
    _down(conn)
    assert not _schema_exists(conn)
    _up(conn)
    assert _schema_exists(conn)


# --- the fetch storage tables (design §5.1, §5.2, §5.4, §9.5) -----------------------------------


def _rule_refusing(conn: Any, sql: str, params: list[Any]) -> str:
    """The name of the rule that refuses this statement."""
    with pytest.raises(psycopg.errors.IntegrityError) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            conn.execute(sql, params)
    return str(raised.value.diag.constraint_name)


def _confirm(conn: Any, cmid: int, idnumber: str) -> str:
    return (
        "INSERT INTO grading.assignment_key "
        "(site_id, moodle_course_id, cmid, b1_idnumber, confirmed_by) "
        f"VALUES ('moodle53', 6, {cmid}, '{idnumber}', 'mentor-sub-1')"
    )


def test_an_assignment_is_confirmed_once_per_cmid_and_per_idnumber(conn: Any) -> None:
    conn.execute(_confirm(conn, 84, "week-2-project"))
    assert (
        _rule_refusing(conn, _confirm(conn, 84, "week-3-project"), [])
        == "assignment_key_one_per_cmid"
    )
    assert (
        _rule_refusing(conn, _confirm(conn, 85, "week-2-project"), [])
        == "assignment_key_one_per_idnumber"
    )


def test_a_snapshot_needs_a_sha256_hash_and_is_kept_once_per_hash(conn: Any) -> None:
    insert = (
        "INSERT INTO grading.marking_table_snapshot "
        "(site_id, moodle_course_id, assignment_idnumber, table_hash, parsed) "
        "VALUES ('moodle53', 6, 'week-4-project', %s, '{}'::jsonb)"
    )
    assert (
        _rule_refusing(conn, insert, ["not-a-hash"])
        == "marking_table_snapshot_table_hash_check"
    )
    conn.execute(insert, ["a" * 64])
    assert (
        _rule_refusing(conn, insert, ["a" * 64])
        == "marking_table_snapshot_one_per_table"
    )


def test_a_version_needs_a_snapshot_of_the_same_assignment(conn: Any) -> None:
    other = _snapshot(conn, "week-5-project")
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _version(conn, marking_table_snapshot_id=other)
    assert raised.value.diag.constraint_name == "submission_version_snapshot_fk"


@pytest.mark.parametrize(
    ("constraint", "change"),
    [
        ("submission_version_version_key_check", {"version_key": "attempt-0"}),
        ("submission_version_state_check", {"state": "graded"}),
        ("submission_version_learner_ref_check", {"learner_ref": 0}),
        ("submission_version_moodle_snapshot_check", {"moodle_snapshot": "[]"}),
    ],
)
def test_a_bad_version_is_refused_by_its_rule(
    conn: Any, constraint: str, change: dict[str, Any]
) -> None:
    with pytest.raises(psycopg.errors.IntegrityError) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _version(conn, **change)
    assert raised.value.diag.constraint_name == constraint


def test_the_same_version_is_stored_once_and_a_resubmission_is_a_new_row(
    conn: Any,
) -> None:
    snapshot = _snapshot(conn)
    _version(conn, version_key="0:100", marking_table_snapshot_id=snapshot)
    with pytest.raises(psycopg.errors.UniqueViolation) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _version(conn, version_key="0:100", marking_table_snapshot_id=snapshot)
    assert raised.value.diag.constraint_name == "submission_version_one_per_version"
    _version(conn, version_key="1:200", marking_table_snapshot_id=snapshot)


def test_a_job_must_name_a_version_that_exists(conn: Any) -> None:
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _job(
                conn,
                type="check",
                version_id=uuid.uuid4(),
                idempotency_key=f"check:{uuid.uuid4()}:r",
            )
    assert raised.value.diag.constraint_name == "job_version_fk"


def test_an_excerpt_is_one_per_source_expires_later_and_is_readme_or_report(
    conn: Any,
) -> None:
    version = _version(conn)
    insert = (
        "INSERT INTO grading.submission_excerpt (version_id, source, text, expires_at) "
        "VALUES (%s, %s, 'An excerpt.', now() + %s::interval)"
    )
    conn.execute(insert, [version, "report", "30 days"])
    assert (
        _rule_refusing(conn, insert, [version, "report", "30 days"])
        == "submission_excerpt_one_per_source"
    )
    assert (
        _rule_refusing(conn, insert, [version, "readme", "-1 day"])
        == "submission_excerpt_expires_later"
    )
    assert (
        _rule_refusing(conn, insert, [version, "notes", "30 days"])
        == "submission_excerpt_source_check"
    )


# --- the check result tables (design §5.2; PRD C3.5) ---------------------------------------------

CHECK_INSERT = (
    "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, "
    "result, reason_code, evidence, learner_originated, duration_ms) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
)


def _check_run(conn: Any) -> uuid.UUID:
    row = conn.execute(
        "INSERT INTO grading.check_run (version_id, job_id) VALUES (%s, %s) RETURNING id",
        [_version(conn), _job(conn)],
    ).fetchone()
    return row[0]


def _check(run: uuid.UUID, **change: Any) -> list[Any]:
    values: dict[str, Any] = {
        "check_run_id": run,
        "check_key": "2.1",
        "check_name": "http_ok",
        "check_arg": "demo_url",
        "result": "pass",
        "reason_code": None,
        "evidence": "HTTP 200 in 412 ms",
        "learner_originated": False,
        "duration_ms": 412,
    } | change
    return list(values.values())


def test_a_check_run_needs_a_version_and_its_checks_a_run(conn: Any) -> None:
    missing = uuid.uuid4()
    assert (
        _rule_refusing(
            conn,
            "INSERT INTO grading.check_run (version_id) VALUES (%s)",
            [missing],
        )
        == "check_run_version_id_fkey"
    )
    assert _rule_refusing(conn, CHECK_INSERT, _check(missing)) == (
        "submission_check_check_run_id_fkey"
    )
    # A run started by hand names no job.
    conn.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s)", [_version(conn)]
    )


def test_a_check_is_stored_once_per_key_with_its_result(conn: Any) -> None:
    run = _check_run(conn)
    conn.execute(CHECK_INSERT, _check(run))
    conn.execute(
        CHECK_INSERT,
        _check(
            run,
            check_key="2.2",
            result="fail",
            reason_code="http_status",
            evidence="HTTP 404",
        ),
    )
    assert (
        _rule_refusing(conn, CHECK_INSERT, _check(run))
        == "submission_check_one_per_key"
    )


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ({"check_name": "port_scan"}, "submission_check_name_check"),
        (
            {"result": "skipped", "reason_code": "not_run"},
            "submission_check_result_check",
        ),
        ({"reason_code": "http_status"}, "submission_check_reason_unless_pass"),
        (
            {"result": "error", "reason_code": None},
            "submission_check_reason_unless_pass",
        ),
        ({"check_key": "0.1"}, "submission_check_check_key_check"),
        ({"check_key": "2"}, "submission_check_check_key_check"),
        ({"evidence": "x" * 501}, "submission_check_evidence_check"),
        ({"duration_ms": -1}, "submission_check_duration_ms_check"),
        ({"check_arg": ""}, "submission_check_check_arg_check"),
        (
            {"result": "fail", "reason_code": "Not A Code"},
            "submission_check_reason_code_check",
        ),
    ],
    ids=[
        "an unknown check",
        "an unknown result",
        "a pass with a reason",
        "an error without a reason",
        "criterion 0",
        "no check number",
        "evidence too long",
        "negative time",
        "an empty argument",
        "a reason that is not a code",
    ],
)
def test_a_bad_check_is_refused_by_its_rule(
    conn: Any, change: dict[str, Any], constraint: str
) -> None:
    assert (
        _rule_refusing(conn, CHECK_INSERT, _check(_check_run(conn), **change))
        == constraint
    )


# --- drafts, approvals and write attempts (design §5.2, §5.3, §10.1) ------------------------------


def _draft_set(conn: Any, version: uuid.UUID | None = None, **change: Any) -> uuid.UUID:
    values: dict[str, Any] = {
        "version_id": version or _version(conn),
        "prompt_version": "grade_draft@1",
        "status": "ok",
        "reason_code": None,
    } | change
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    return conn.execute(
        f"INSERT INTO grading.draft_set ({columns}) VALUES ({marks}) RETURNING id",
        list(values.values()),
    ).fetchone()[0]


DRAFT_INSERT = (
    "INSERT INTO grading.draft (draft_set_id, criterion_key, score, status, evidence) "
    'VALUES (%s, %s, %s, %s, \'[{"kind":"test"}]\'::jsonb)'
)
DRAFT_EMPTY_EVIDENCE_INSERT = (
    "INSERT INTO grading.draft (draft_set_id, criterion_key, score, status, evidence) "
    "VALUES (%s, %s, %s, %s, '[]'::jsonb)"
)
APPROVAL_INSERT = (
    "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
    "based_on_event_id, approver_sub, before, after) "
    "VALUES (%s, %s, %s, %s, %s, 'mentor-sub-1', '{}'::jsonb, '{}'::jsonb) RETURNING id"
)
WRITE_INSERT = (
    "INSERT INTO grading.write_attempt (version_id, draft_set_id, idempotency_key, status, "
    "intended, moodle_snapshot, error_code, finished_at) "
    "VALUES (%s, %s, %s, %s, '{}'::jsonb, '{}'::jsonb, %s, %s)"
)


def test_a_draft_is_one_per_criterion_and_scored_only_when_available(conn: Any) -> None:
    drafts = _draft_set(conn)
    conn.execute(DRAFT_INSERT, [drafts, "1", 6, "ok"])
    conn.execute(DRAFT_INSERT, [drafts, "2", None, "unavailable"])
    assert _rule_refusing(conn, DRAFT_INSERT, [drafts, "1", 4, "ok"]) == (
        "draft_one_per_criterion"
    )
    assert _rule_refusing(conn, DRAFT_INSERT, [drafts, "3", 4, "unavailable"]) == (
        "draft_score_unless_unavailable"
    )
    assert _rule_refusing(conn, DRAFT_INSERT, [drafts, "3", None, "ok"]) == (
        "draft_score_unless_unavailable"
    )
    assert (
        _rule_refusing(conn, DRAFT_INSERT, [drafts, "3", -1, "ok"])
        == "draft_score_check"
    )
    for special in ("NaN", "Infinity"):
        assert (
            _rule_refusing(conn, DRAFT_INSERT, [drafts, "3", special, "ok"])
            == "draft_score_finite_check"
        )
    assert (
        _rule_refusing(conn, DRAFT_INSERT, [drafts, "3", "-Infinity", "ok"])
        == "draft_score_check"
    )
    assert (
        _rule_refusing(conn, DRAFT_EMPTY_EVIDENCE_INSERT, [drafts, "3", 1, "ok"])
        == "draft_score_has_evidence"
    )
    assert _rule_refusing(conn, DRAFT_INSERT, [drafts, "0", 1, "ok"]) == (
        "draft_criterion_key_check"
    )
    assert (
        _rule_refusing(conn, DRAFT_INSERT, [drafts, "3", 1, "maybe"])
        == "draft_status_check"
    )


def test_a_draft_set_says_why_unless_it_is_usable(conn: Any) -> None:
    with pytest.raises(psycopg.errors.IntegrityError) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _draft_set(conn, status="unavailable")
    assert raised.value.diag.constraint_name == "draft_set_reason_unless_ok"
    _draft_set(conn, status="unavailable", reason_code="model_unavailable")


def test_draft_set_check_run_must_belong_to_the_same_version(conn: Any) -> None:
    version_a, version_b = _version(conn), _version(conn)
    check_run = conn.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id",
        [version_a],
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.ForeignKeyViolation) as raised:  # type: ignore[union-attr]
        with conn.transaction():
            _draft_set(conn, version_b, check_run_id=check_run)
    assert raised.value.diag.constraint_name == "draft_set_check_run_version_fk"


def test_approval_events_cannot_be_changed_or_deleted(conn: Any) -> None:
    drafts = _draft_set(conn)
    conn.execute(DRAFT_INSERT, [drafts, "1", 5, "ok"])
    version = conn.execute(
        "SELECT version_id FROM grading.draft_set WHERE id = %s", [drafts]
    ).fetchone()[0]
    event = conn.execute(
        APPROVAL_INSERT, [version, drafts, "1", "approve", None]
    ).fetchone()[0]
    for statement in (
        "UPDATE grading.approval SET action = 'reject' WHERE id = %s",
        "DELETE FROM grading.approval WHERE id = %s",
    ):
        with pytest.raises(psycopg.errors.RaiseException):  # type: ignore[union-attr]
            with conn.transaction():
                conn.execute(statement, [event])
    with pytest.raises(psycopg.errors.RaiseException):  # type: ignore[union-attr]
        with conn.transaction():
            conn.execute("TRUNCATE grading.approval")
    assert conn.execute(
        "SELECT action FROM grading.approval WHERE id = %s", [event]
    ).fetchone() == ("approve",)


def test_two_mentors_cannot_both_act_on_the_same_prior_event(conn: Any) -> None:
    drafts = _draft_set(conn)
    conn.execute(DRAFT_INSERT, [drafts, "1", 5, "ok"])
    version = conn.execute(
        "SELECT version_id FROM grading.draft_set WHERE id = %s", [drafts]
    ).fetchone()[0]
    first = conn.execute(
        APPROVAL_INSERT, [version, drafts, "1", "approve", None]
    ).fetchone()[0]
    conn.execute(DRAFT_INSERT, [drafts, "2", 5, "ok"])
    # A second first decision on the same criterion is refused...
    assert _rule_refusing(
        conn, APPROVAL_INSERT, [version, drafts, "1", "edit", None]
    ) == ("approval_one_per_prior_event")
    # ...and so is a second event on the same prior one.
    conn.execute(APPROVAL_INSERT, [version, drafts, "1", "edit", first])
    assert _rule_refusing(
        conn, APPROVAL_INSERT, [version, drafts, "1", "reject", first]
    ) == ("approval_one_per_prior_event")
    assert _rule_refusing(
        conn, APPROVAL_INSERT, [version, drafts, "1", "edit", uuid.uuid4()]
    ) == ("approval_based_on_event_same_criterion_fk")
    assert _rule_refusing(
        conn, APPROVAL_INSERT, [version, drafts, "2", "edit", first]
    ) == ("approval_based_on_event_same_criterion_fk")
    assert _rule_refusing(
        conn, APPROVAL_INSERT, [version, drafts, "2", "maybe", None]
    ) == ("approval_action_check")


def test_approval_must_match_the_draft_set_version_and_criterion(conn: Any) -> None:
    version_a, version_b = _version(conn), _version(conn)
    drafts = _draft_set(conn, version_a)
    conn.execute(DRAFT_INSERT, [drafts, "1", 5, "ok"])
    assert (
        _rule_refusing(conn, APPROVAL_INSERT, [version_b, drafts, "1", "approve", None])
        == "approval_draft_set_version_fk"
    )
    assert (
        _rule_refusing(conn, APPROVAL_INSERT, [version_a, drafts, "2", "approve", None])
        == "approval_draft_criterion_fk"
    )


def test_a_write_attempt_is_once_per_key_and_ends_with_a_reason(conn: Any) -> None:
    drafts = _draft_set(conn)
    version = conn.execute(
        "SELECT version_id FROM grading.draft_set WHERE id = %s", [drafts]
    ).fetchone()[0]
    conn.execute(WRITE_INSERT, [version, drafts, "write:v1:e1", "intent", None, None])
    assert _rule_refusing(
        conn, WRITE_INSERT, [version, drafts, "write:v1:e1", "intent", None, None]
    ) == ("write_attempt_idempotency_key_key")
    assert _rule_refusing(
        conn, WRITE_INSERT, [version, drafts, "write:v1:e2", "written", None, None]
    ) == ("write_attempt_finished_unless_intent")
    assert _rule_refusing(
        conn,
        WRITE_INSERT,
        [version, drafts, "write:v1:e3", "intent", None, "2026-12-16"],
    ) == ("write_attempt_finished_unless_intent")
    assert _rule_refusing(
        conn,
        WRITE_INSERT,
        [version, drafts, "write:v1:e4", "refused", None, "2026-12-16"],
    ) == ("write_attempt_reason_when_not_written")
    assert _rule_refusing(
        conn, WRITE_INSERT, [version, drafts, "write:v1:e5", "sent", None, "2026-12-16"]
    ) == ("write_attempt_status_check")
    conn.execute(
        WRITE_INSERT,
        [
            version,
            drafts,
            "write:v1:e6",
            "refused",
            "refused_state_unknown",
            "2026-12-16",
        ],
    )


def test_write_attempt_must_match_the_draft_set_version(conn: Any) -> None:
    version_a, version_b = _version(conn), _version(conn)
    drafts = _draft_set(conn, version_a)
    assert (
        _rule_refusing(
            conn,
            WRITE_INSERT,
            [version_b, drafts, f"write:{version_b}:event", "intent", None, None],
        )
        == "write_attempt_draft_set_version_fk"
    )


# --- similarity fingerprints and flags (design §3.1, §5.2; FR-G-04) -----------------------------

FINGERPRINT_INSERT = (
    "INSERT INTO grading.similarity_fingerprint "
    "(version_id, kind, method_version, fingerprint, status) VALUES (%s, %s, %s, %s, %s) "
    "RETURNING id"
)
FLAG_INSERT = (
    "INSERT INTO grading.similarity_flag "
    "(version_a, version_b, score, threshold, kind, method_version, acknowledged_by, "
    "acknowledged_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id"
)
HASHES = '{"hashes": [[123456, "report", 3]]}'


def _pair(conn: Any) -> tuple[uuid.UUID, uuid.UUID]:
    """Two versions of the same assignment, the smaller id first."""
    first, second = _version(conn, learner_ref=31), _version(conn, learner_ref=32)
    return (first, second) if str(first) < str(second) else (second, first)


def _flag(conn: Any, **change: Any) -> list[Any]:
    a, b = _pair(conn)
    values: dict[str, Any] = {
        "version_a": a,
        "version_b": b,
        "score": 0.6,
        "threshold": 0.5,
        "kind": "report",
        "method_version": "w-k5-w4",
        "acknowledged_by": None,
        "acknowledged_at": None,
    } | change
    return list(values.values())


def test_a_fingerprint_is_kept_once_per_version_kind_and_method(conn: Any) -> None:
    version = _version(conn)
    conn.execute(FINGERPRINT_INSERT, [version, "report", "w-k5-w4", HASHES, "ok"])
    conn.execute(FINGERPRINT_INSERT, [version, "code", "w-k5-w4", HASHES, "ok"])
    conn.execute(FINGERPRINT_INSERT, [version, "report", "w-k7-w4", HASHES, "ok"])
    assert (
        _rule_refusing(
            conn, FINGERPRINT_INSERT, [version, "report", "w-k5-w4", HASHES, "ok"]
        )
        == "similarity_fingerprint_one_per_method"
    )


@pytest.mark.parametrize(
    ("kind", "method", "fingerprint", "status", "rule"),
    [
        ("readme", "w-k5-w4", HASHES, "ok", "similarity_fingerprint_kind_check"),
        ("report", "w-k5-w4", "{}", "none", "similarity_fingerprint_status_check"),
        (
            "report",
            "w-k5-w4",
            HASHES,
            "not_checked",
            "similarity_fingerprint_empty_unless_ok",
        ),
        ("report", "", HASHES, "ok", "similarity_fingerprint_method_version_check"),
        (
            "report",
            "w-k5-w4",
            "[1, 2]",
            "ok",
            "similarity_fingerprint_fingerprint_check",
        ),
    ],
)
def test_a_bad_fingerprint_is_refused_by_its_rule(
    conn: Any, kind: str, method: str, fingerprint: str, status: str, rule: str
) -> None:
    params = [_version(conn), kind, method, fingerprint, status]
    assert _rule_refusing(conn, FINGERPRINT_INSERT, params) == rule


def test_a_version_that_could_not_be_fingerprinted_keeps_nothing(conn: Any) -> None:
    row = conn.execute(
        FINGERPRINT_INSERT, [_version(conn), "code", "w-k5-w4", "{}", "not_checked"]
    ).fetchone()
    assert row[0]


def test_a_flag_is_stored_once_per_pair_kind_and_method(conn: Any) -> None:
    params = _flag(conn)
    conn.execute(FLAG_INSERT, params)
    code = [*params]
    code[4] = "code"
    conn.execute(FLAG_INSERT, code)
    assert _rule_refusing(conn, FLAG_INSERT, params) == "similarity_flag_one_per_pair"


def test_a_pair_is_stored_smaller_id_first_and_never_with_itself(conn: Any) -> None:
    a, b = _pair(conn)
    assert (
        _rule_refusing(conn, FLAG_INSERT, _flag(conn, version_a=b, version_b=a))
        == "similarity_flag_pair_ordered"
    )
    assert (
        _rule_refusing(conn, FLAG_INSERT, _flag(conn, version_a=a, version_b=a))
        == "similarity_flag_pair_ordered"
    )


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ({"score": 0.4}, "similarity_flag_reaches_threshold"),
        ({"score": 1.5, "threshold": 0.5}, "similarity_flag_score_check"),
        ({"threshold": 0.0, "score": 0.2}, "similarity_flag_threshold_check"),
        ({"kind": "readme"}, "similarity_flag_kind_check"),
        ({"acknowledged_by": "mentor-sub-1"}, "similarity_flag_acknowledged_together"),
        ({"acknowledged_by": ""}, "similarity_flag_acknowledged_by_check"),
    ],
)
def test_a_bad_flag_is_refused_by_its_rule(
    conn: Any, change: dict[str, Any], rule: str
) -> None:
    assert _rule_refusing(conn, FLAG_INSERT, _flag(conn, **change)) == rule


def test_a_flag_records_who_acknowledged_it_and_when(conn: Any) -> None:
    row = conn.execute(
        FLAG_INSERT,
        _flag(conn, acknowledged_by="mentor-sub-1", acknowledged_at="now()"),
    ).fetchone()
    assert row[0]


def test_a_flag_needs_versions_that_exist(conn: Any) -> None:
    missing = uuid.UUID(
        "ffffffff-ffff-4fff-bfff-ffffffffffff"
    )  # sorts after any real id
    params = _flag(conn, version_a=_version(conn), version_b=missing)
    assert _rule_refusing(conn, FLAG_INSERT, params) == "similarity_flag_version_b_fkey"

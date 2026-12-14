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
        version_id=uuid.uuid4(),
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
        version_id=uuid.uuid4(),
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
    conn.execute("DELETE FROM grading.job")
    conn.execute("DELETE FROM grading.worker_heartbeat")
    _down(conn)
    assert not _schema_exists(conn)
    _up(conn)
    assert _schema_exists(conn)

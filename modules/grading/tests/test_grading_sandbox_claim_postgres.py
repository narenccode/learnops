"""The sandbox host's claim and extend functions on PostgreSQL 16 (design §9.2.6; test T54 in part).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The role
file is applied as written, with the role names made unique; the tests act as the sandbox role with
SET ROLE. Time is moved by editing lease_expires_at, never by waiting.
"""

from __future__ import annotations

import os
import secrets
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
DB_FOLDER = Path(__file__).resolve().parents[1] / "db"
ROLE = f"grading_sandbox_{secrets.token_hex(4)}"
VERSION = uuid.UUID(int=7)

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None
Jsonb = pytest.importorskip("psycopg.types.json").Jsonb if URL else None


def _sql(name: str) -> str:
    return (
        (DB_FOLDER / name).read_text(encoding="utf-8").replace("grading_sandbox", ROLE)
    )


def _migrations() -> list[Any]:
    from db_migrate.discovery import discover

    found = discover(ROOT)
    return [m for m in found if m.area == "shared"] + [
        m for m in found if m.area == "grading"
    ]


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    """The owner's connection: it ran the migrations, so it applies the role file."""
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        conn.execute(_sql("grading_sandbox_role.sql"))
        conn.execute(
            "INSERT INTO grading.marking_table_snapshot (id, site_id, moodle_course_id, "
            "assignment_idnumber, table_hash, parsed) VALUES (%s, 'moodle53', 6, "
            "'week-2-project', %s, '{}'::jsonb)",
            [uuid.UUID(int=8), "b" * 64],
        )
        conn.execute(
            "INSERT INTO grading.submission_version (id, site_id, moodle_course_id, "
            "assignment_idnumber, learner_ref, version_key, moodle_snapshot, "
            "marking_table_snapshot_id) VALUES (%s, 'moodle53', 6, 'week-2-project', 21, "
            "'0:1', '{}'::jsonb, %s)",
            [VERSION, uuid.UUID(int=8)],
        )
        try:
            yield conn
        finally:
            conn.execute("DELETE FROM grading.job")
            conn.execute("DELETE FROM shared.audit_log")
            conn.execute(_sql("grading_sandbox_role_undo.sql"))
            assert _public_may_create_temporary(
                conn
            ), "the undo did not give TEMPORARY back"
            for migration in reversed(_migrations()):
                with conn.transaction():
                    conn.execute(migration.down_sql)
            conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    database.execute("DELETE FROM grading.job")
    database.execute("DELETE FROM shared.audit_log")
    database.execute(
        "UPDATE grading.sandbox_limit SET max_concurrent = 2, lease_s = 120"
    )
    return database


def _public_may_create_temporary(conn: Any) -> bool:
    row = conn.execute(
        "SELECT EXISTS (SELECT FROM pg_database d, "
        "LATERAL aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a "
        "WHERE d.datname = current_database() AND a.grantee = 0 "
        "AND a.privilege_type = 'TEMPORARY')"
    ).fetchone()
    return bool(row[0])


def _as_sandbox() -> Any:
    assert psycopg is not None
    conn = psycopg.connect(URL, autocommit=True)
    conn.execute(f'SET ROLE "{ROLE}"')
    return conn


@pytest.fixture
def sandbox(db: Any) -> Iterator[Any]:
    with _as_sandbox() as conn:
        yield conn


def _job(db: Any, *, type_: str = "check", max_attempts: int = 3) -> uuid.UUID:
    row = db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "max_attempts, idempotency_key) VALUES (%s, %s, 'moodle53', 6, %s, "
        '\'{"image": "python"}\'::jsonb, %s, %s) RETURNING id',
        [uuid.uuid4(), type_, VERSION, max_attempts, f"{type_}:{uuid.uuid4()}"],
    ).fetchone()
    return uuid.UUID(str(row[0]))


def _claim(conn: Any) -> Any:
    return conn.execute("SELECT * FROM grading.sandbox_claim()").fetchone()


def _extend(conn: Any, job: uuid.UUID, token: uuid.UUID) -> bool:
    return bool(
        conn.execute("SELECT grading.sandbox_extend(%s, %s)", [job, token]).fetchone()[
            0
        ]
    )


def _expire(db: Any, job: uuid.UUID) -> None:
    db.execute(
        "UPDATE grading.job SET lease_expires_at = now() - interval '1 second' WHERE id = %s",
        [job],
    )


def test_a_claim_leases_the_oldest_check_job_under_a_token(
    db: Any, sandbox: Any
) -> None:
    first = _job(db)
    _job(db)

    job, token, payload, lease_s = _claim(sandbox)

    assert (job, payload, lease_s) == (first, {"image": "python"}, 120)
    status, owner, attempts = db.execute(
        "SELECT status, lease_owner, attempts FROM grading.job WHERE id = %s", [job]
    ).fetchone()
    assert (status, owner, attempts) == ("running", f"sandbox:{token}", 1)


def test_only_check_jobs_are_given_out(db: Any, sandbox: Any) -> None:
    _job(db, type_="draft")
    _job(db, type_="http_check")

    assert _claim(sandbox) is None


def test_the_cap_holds_and_an_expired_lease_frees_its_place(
    db: Any, sandbox: Any
) -> None:
    for _ in range(3):
        _job(db)
    held = _claim(sandbox)
    assert _claim(sandbox) is not None
    assert _claim(sandbox) is None  # two are held

    _expire(db, held[0])

    again = _claim(sandbox)
    assert again is not None and again[1] != held[1]


def test_two_sessions_cannot_both_take_the_last_place(db: Any, sandbox: Any) -> None:
    db.execute("UPDATE grading.sandbox_limit SET max_concurrent = 1")
    _job(db)
    _job(db)
    with _as_sandbox() as other:
        with sandbox.transaction():
            assert _claim(sandbox) is not None
            other.execute("SET lock_timeout = '500ms'")
            with pytest.raises(psycopg.errors.LockNotAvailable):
                _claim(other)  # it waits for the first claim to commit
        assert _claim(other) is None


def test_a_rolled_back_claim_gives_the_same_job_again(db: Any, sandbox: Any) -> None:
    """A compromised host cannot read the whole queue by claiming and rolling back."""
    first = _job(db)
    _job(db)
    db.execute("UPDATE grading.sandbox_limit SET max_concurrent = 1")
    for _ in range(2):
        with sandbox.transaction(force_rollback=True):
            assert _claim(sandbox)[0] == first


def test_a_claim_outside_read_committed_is_refused(db: Any, sandbox: Any) -> None:
    _job(db)
    sandbox.execute("SET default_transaction_isolation = 'repeatable read'")

    with pytest.raises(psycopg.errors.RaiseException):
        _claim(sandbox)


def test_only_the_holder_extends_a_live_lease(db: Any, sandbox: Any) -> None:
    _job(db)
    job, token, _, _ = _claim(sandbox)

    assert _extend(sandbox, job, token)
    assert not _extend(sandbox, job, uuid.uuid4())
    assert not _extend(sandbox, uuid.uuid4(), token)

    _expire(db, job)
    assert not _extend(sandbox, job, token)


def test_a_job_with_no_attempt_left_fails_and_is_audited(db: Any, sandbox: Any) -> None:
    job = _job(db, max_attempts=1)
    _claim(sandbox)
    _expire(db, job)

    assert _claim(sandbox) is None

    row = db.execute(
        "SELECT status, error_code FROM grading.job WHERE id = %s", [job]
    ).fetchone()
    assert row == ("failed", "attempts_exhausted")
    audit = db.execute("SELECT actor, action FROM shared.audit_log").fetchall()
    assert audit == [("system:sandbox", "job.failed")]


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM grading.job",
        "SELECT * FROM grading.sandbox_limit",
        "UPDATE grading.sandbox_limit SET max_concurrent = 32",
        "SELECT * FROM shared.audit_log",
        "CREATE TABLE grading.mine (x int)",
    ],
)
def test_the_sandbox_role_has_no_table_access(sandbox: Any, statement: str) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        sandbox.execute(statement)


def test_public_cannot_run_the_functions(db: Any) -> None:
    other = f"{ROLE}_other"
    db.execute(f'CREATE ROLE "{other}"')
    try:
        db.execute(f'GRANT USAGE ON SCHEMA grading TO "{other}"')
        with db.transaction(force_rollback=True):
            db.execute(f'SET LOCAL ROLE "{other}"')
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                _claim(db)
    finally:
        db.execute(f'REVOKE ALL ON SCHEMA grading FROM "{other}"')
        db.execute(f'DROP ROLE "{other}"')


def test_the_functions_are_owned_by_the_role_without_login_and_pin_the_path(
    db: Any,
) -> None:
    rows = db.execute(
        "SELECT r.rolname, r.rolcanlogin, p.prosecdef, p.proconfig FROM pg_proc p "
        "JOIN pg_roles r ON r.oid = p.proowner "
        "WHERE p.pronamespace = 'grading'::regnamespace AND p.proname LIKE 'sandbox%'"
    ).fetchall()
    assert len(rows) == 3
    for owner, login, definer, config in rows:
        assert (owner, login, definer) == (f"{ROLE}_fn", False, True)
        assert config == ["search_path=pg_catalog, grading, pg_temp"]


def test_the_role_file_takes_the_right_to_create_temporary_objects_away(
    db: Any, sandbox: Any
) -> None:
    assert not _public_may_create_temporary(db)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        sandbox.execute("CREATE TEMPORARY TABLE probe (x int)")


@pytest.mark.parametrize("public_had_it", [True, False])
def test_the_undo_restores_what_public_had_before_the_role_file(
    db: Any, public_had_it: bool
) -> None:
    name = db.execute("SELECT quote_ident(current_database())").fetchone()[0]
    db.execute(_sql("grading_sandbox_role_undo.sql"))
    try:
        if not public_had_it:
            db.execute(f"REVOKE TEMPORARY ON DATABASE {name} FROM PUBLIC")
        db.execute(_sql("grading_sandbox_role.sql"))
        db.execute(_sql("grading_sandbox_role.sql"))  # a second run keeps the note
        assert not _public_may_create_temporary(db)

        db.execute(_sql("grading_sandbox_role_undo.sql"))

        assert _public_may_create_temporary(db) is public_had_it
    finally:
        db.execute(f"GRANT TEMPORARY ON DATABASE {name} TO PUBLIC")
        db.execute(_sql("grading_sandbox_role.sql"))


@pytest.fixture
def may_create_temporary(db: Any) -> Iterator[None]:
    """The role file takes the right away; the search_path attack needs it back to test the functions."""
    name = db.execute("SELECT quote_ident(current_database())").fetchone()[0]
    db.execute(f'GRANT TEMPORARY ON DATABASE {name} TO "{ROLE}"')
    try:
        yield
    finally:
        db.execute(f'REVOKE TEMPORARY ON DATABASE {name} FROM "{ROLE}"')


def test_the_role_file_runs_again(db: Any) -> None:
    db.execute(_sql("grading_sandbox_role.sql"))


def test_a_queued_job_with_no_attempt_left_is_not_given_out(
    db: Any, sandbox: Any
) -> None:
    job = _job(db, max_attempts=2)
    db.execute("UPDATE grading.job SET attempts = 2 WHERE id = %s", [job])

    assert _claim(sandbox) is None

    row = db.execute(
        "SELECT status, error_code FROM grading.job WHERE id = %s", [job]
    ).fetchone()
    assert row == ("failed", "attempts_exhausted")
    audit = db.execute("SELECT actor, action FROM shared.audit_log").fetchall()
    assert audit == [("system:sandbox", "job.failed")]


@pytest.mark.parametrize(
    ("create", "drop"),
    [
        (
            "CREATE FUNCTION public.{name}() RETURNS int LANGUAGE sql SECURITY DEFINER AS 'SELECT 1'",
            "DROP FUNCTION public.{name}()",
        ),
        ("CREATE TYPE public.{name} AS (x int)", "DROP TYPE public.{name}"),
    ],
)
def test_the_role_file_refuses_an_owner_role_that_owns_something_else(
    db: Any, create: str, drop: str
) -> None:
    name = f"planted_{secrets.token_hex(4)}"
    kind = "FUNCTION" if "FUNCTION" in create else "TYPE"
    suffix = "()" if kind == "FUNCTION" else ""
    db.execute(create.format(name=name))
    try:
        db.execute(f'ALTER {kind} public.{name}{suffix} OWNER TO "{ROLE}_fn"')
        db.execute(
            f'ALTER ROLE "{ROLE}" CREATEDB'
        )  # the file would take this away again
        with pytest.raises(psycopg.errors.RaiseException, match="owns objects"):
            db.execute(_sql("grading_sandbox_role.sql"))
        db.execute("ROLLBACK")
        row = db.execute(
            "SELECT rolcreatedb FROM pg_roles WHERE rolname = %s", [ROLE]
        ).fetchone()
        assert row[0], "the refused run changed the role"
    finally:
        db.execute(f'ALTER ROLE "{ROLE}" NOCREATEDB')
        db.execute(drop.format(name=name))


# -- search_path (design §9.2.6, T54) ---------------------------------------------------------------

FUNCTIONS = ("sandbox_claim", "sandbox_extend", "sandbox_submit")


def test_every_function_searches_the_temporary_schema_last(db: Any) -> None:
    rows = db.execute(
        "SELECT p.proname, p.proconfig FROM pg_proc p "
        "JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'grading' AND p.prosecdef ORDER BY 1"
    ).fetchall()
    assert [r[0] for r in rows] == list(FUNCTIONS)
    assert all(r[1] == ["search_path=pg_catalog, grading, pg_temp"] for r in rows)


def test_public_cannot_execute_the_functions(db: Any) -> None:
    granted = db.execute(
        "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace, "
        "LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a "
        "WHERE n.nspname = 'grading' AND p.prosecdef AND a.grantee = 0"
    ).fetchall()
    assert granted == []


@pytest.mark.parametrize("function", FUNCTIONS)
def test_temporary_objects_never_run_inside_a_function(
    db: Any, may_create_temporary: None, sandbox: Any, function: str
) -> None:
    """A temporary domain named like a type would run its check with the function owner's rights.
    Each function runs its successful path, in a session of its own (a session keeps what it compiled).
    """
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id", [VERSION]
    ).fetchone()[0]
    job = _job(db)
    db.execute(
        "UPDATE grading.job SET payload = jsonb_build_object('check_run', %s::text, "
        "'repo_url', 'https://git.example.test/t/t.git', "
        """'checks', '[{"key":"1.1","name":"repo_clone","arg":null}]'::jsonb) WHERE id = %s""",
        [str(run), job],
    )
    token = uuid.uuid4()
    if function != "sandbox_claim":
        db.execute(
            "UPDATE grading.job SET status = 'running', attempts = 1, lease_owner = %s, "
            "lease_expires_at = now() + interval '1 minute' WHERE id = %s",
            [f"sandbox:{token}", job],
        )
    # A sequence keeps its value when an error rolls the call back, so a hit is never lost.
    sandbox.execute("CREATE TEMPORARY SEQUENCE hits")
    sandbox.execute("GRANT USAGE ON SEQUENCE pg_temp.hits TO PUBLIC")
    sandbox.execute(
        "CREATE FUNCTION pg_temp.seen() RETURNS pg_catalog.bool LANGUAGE plpgsql AS "
        f"$$ BEGIN IF current_user <> '{ROLE}' THEN PERFORM pg_catalog.nextval('pg_temp.hits'); "
        "END IF; RETURN true; END $$"
    )
    for name in ("uuid", "text", "jsonb", "timestamptz", "int4", "bool"):
        sandbox.execute(
            f"CREATE DOMAIN pg_temp.{name} AS pg_catalog.{name} CHECK (pg_temp.seen())"
        )

    failure = None
    try:
        if function == "sandbox_claim":
            assert _claim(sandbox)[0] == job
        elif function == "sandbox_extend":
            assert _extend(sandbox, job, token) is True
        else:
            answer = sandbox.execute(
                "SELECT grading.sandbox_submit(%s, %s, %s, 'ok', %s, %s)",
                [
                    job,
                    token,
                    Jsonb(
                        [
                            {
                                "key": "1.1",
                                "result": "pass",
                                "evidence": "found",
                                "duration_ms": 5,
                            }
                        ]
                    ),
                    Jsonb({"text": "made up", "truncated": False}),
                    Jsonb(
                        {"method_version": "t54", "status": "not_checked", "value": {}}
                    ),
                ],
            ).fetchone()[0]
            assert answer == "ok"
    except (AssertionError, psycopg.Error) as error:
        failure = error

    assert _trap_ran(sandbox) is False, "temporary code ran inside the function"
    assert failure is None


def _trap_ran(conn: Any) -> bool:
    return bool(conn.execute("SELECT is_called FROM pg_temp.hits").fetchone()[0])


def test_objects_of_the_same_name_in_another_schema_are_not_used(
    db: Any, sandbox: Any
) -> None:
    job = _job(db)
    shadow = f"shadow_{secrets.token_hex(4)}"
    db.execute(f"CREATE SCHEMA {shadow}")
    try:
        db.execute(f"CREATE TABLE {shadow}.job (LIKE grading.job)")
        db.execute(f"CREATE TABLE {shadow}.sandbox_limit (LIKE grading.sandbox_limit)")
        db.execute(
            f"CREATE FUNCTION {shadow}.now() RETURNS timestamptz LANGUAGE sql "
            "AS $$ SELECT '1970-01-01'::timestamptz $$"
        )
        db.execute(f'GRANT USAGE ON SCHEMA {shadow} TO "{ROLE}"')
        sandbox.execute(f"SET search_path = {shadow}, pg_catalog")
        assert sandbox.execute("SELECT now()").fetchone()[0].year == 1970
        row = _claim(sandbox)
        assert row[0] == job
        assert _extend(sandbox, job, row[1]) is True
    finally:
        db.execute(f"DROP SCHEMA {shadow} CASCADE")

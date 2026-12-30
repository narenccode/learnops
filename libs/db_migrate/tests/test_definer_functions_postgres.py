"""Every SECURITY DEFINER function of every module against temporary objects (grading design §9.2.6).

A search_path that does not name pg_temp searches the temporary schema first for tables and types, so
a caller with TEMPORARY can have its own code run with the function owner's rights. The catalogue test
is the guard for functions added later; the call test tries a temporary type against each one.

Needs TEST_DATABASE_URL, an empty throwaway database.
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from db_migrate.discovery import discover

URL = os.environ.get("TEST_DATABASE_URL", "").strip()
psycopg = pytest.importorskip("psycopg") if URL else None
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

ROOT = Path(__file__).resolve().parents[3]
NIL = "NULL"
# How to call each function. A new SECURITY DEFINER function needs a line here.
CALLS = {
    "grading.sandbox_claim": "SELECT * FROM grading.sandbox_claim()",
    "grading.sandbox_extend": f"SELECT grading.sandbox_extend({NIL}, {NIL})",
    "grading.sandbox_submit": f"SELECT grading.sandbox_submit({', '.join([NIL] * 6)})",
    "shared.hosted_spend_usd": "SELECT shared.hosted_spend_usd()",
    "shared.hosted_unreconciled_attempts": "SELECT shared.hosted_unreconciled_attempts()",
    "studio.complete_import": f"SELECT studio.complete_import({', '.join([NIL] * 7)})",
    "studio.delete_cli_build": f"SELECT * FROM studio.delete_cli_build({NIL})",
}
TYPES = ("uuid", "text", "jsonb", "timestamptz", "int4", "int8", "numeric", "bool")

DEFINERS = (
    "SELECT n.nspname || '.' || p.proname, p.proconfig, p.oid::regprocedure::text, n.nspname "
    "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"
)


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    assert psycopg is not None
    migrations = sorted(discover(ROOT), key=lambda m: m.area != "shared")
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")
        for migration in migrations:
            with conn.transaction():
                conn.execute(migration.up_sql)
        try:
            yield conn
        finally:
            for migration in reversed(migrations):
                with conn.transaction():
                    conn.execute(migration.down_sql)
            conn.execute("DROP SCHEMA shared")


def test_every_definer_function_searches_the_temporary_schema_last(
    database: Any,
) -> None:
    rows = database.execute(DEFINERS).fetchall()
    wrong = [
        name
        for name, config, _, _ in rows
        if not any(
            entry.startswith("search_path=") and entry.endswith(", pg_temp")
            for entry in config or []
        )
    ]
    assert wrong == []


def test_every_definer_function_is_tried(database: Any) -> None:
    assert [r[0] for r in database.execute(DEFINERS).fetchall()] == sorted(CALLS)


def _trap_fires(database: Any, call: str, grants: list[str]) -> bool:
    """Run `call` as a new role that has made temporary types of the common names. True when one of
    their checks ran under another role, which is the function owner."""
    assert psycopg is not None
    role = f"probe_{secrets.token_hex(4)}"
    database.execute(f"CREATE ROLE {role}")
    try:
        database.execute(
            f"GRANT TEMPORARY ON DATABASE {database.info.dbname} TO {role}"
        )
        for grant in grants:
            database.execute(f"{grant} TO {role}")
        with psycopg.connect(URL, autocommit=True) as conn:
            conn.execute(f"SET ROLE {role}")
            # A sequence keeps its value when an error rolls the call back, so a hit is never lost.
            conn.execute("CREATE TEMPORARY SEQUENCE hits")
            conn.execute("GRANT USAGE ON SEQUENCE pg_temp.hits TO PUBLIC")
            conn.execute(
                "CREATE FUNCTION pg_temp.seen() RETURNS pg_catalog.bool LANGUAGE plpgsql AS "
                f"$$ BEGIN IF current_user <> '{role}' THEN "
                "PERFORM pg_catalog.nextval('pg_temp.hits'); END IF; RETURN true; END $$"
            )
            for name in TYPES:
                conn.execute(
                    f"CREATE DOMAIN pg_temp.{name} AS pg_catalog.{name} CHECK (pg_temp.seen())"
                )
            try:
                conn.execute(call)
            except psycopg.Error:
                pass  # NULL arguments may be refused; what matters is what ran before that
            return bool(
                conn.execute("SELECT is_called FROM pg_temp.hits").fetchone()[0]
            )
    finally:
        database.execute(f"DROP OWNED BY {role}")
        database.execute(f"DROP ROLE {role}")


def test_the_probe_catches_a_function_without_pg_temp(database: Any) -> None:
    database.execute(
        "CREATE FUNCTION public.probe_open() RETURNS int LANGUAGE plpgsql SECURITY DEFINER "
        "SET search_path = pg_catalog AS $$ DECLARE x uuid := pg_catalog.gen_random_uuid(); "
        "BEGIN RETURN 1; END $$"
    )
    try:
        assert _trap_fires(database, "SELECT public.probe_open()", []) is True
    finally:
        database.execute("DROP FUNCTION public.probe_open()")


@pytest.mark.parametrize("function", sorted(CALLS))
def test_temporary_types_never_run_inside_a_function(
    database: Any, function: str
) -> None:
    rows = [r for r in database.execute(DEFINERS).fetchall() if r[0] == function]
    signature, schema = rows[0][2], rows[0][3]
    grants = [
        f"GRANT USAGE ON SCHEMA {schema}",
        f"GRANT EXECUTE ON FUNCTION {signature}",
    ]
    assert _trap_fires(database, CALLS[function], grants) is False

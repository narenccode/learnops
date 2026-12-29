"""shared.hosted_spend_usd() and PostgresSpendSource on PostgreSQL 16 (design §4.2; PRD A15.5).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared migrations are applied with the shared runner's discovery and reverted at the end. Test data
only; the roles made here are dropped again.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import pytest

from model_interface import (
    BudgetExceeded,
    PostgresCallLogger,
    UnreconciledSpend,
    PostgresSpendSource,
    configure_call_logger,
    configure_spend_source,
)
from model_interface.call_log import CallRecord
from model_interface.providers import HostedProvider, TransportReply
from model_interface.registry import TaskRegistry
from model_interface.runner import run

from .echo_task import ECHO_OUTPUT
from .mock_transport import TEST_PRICES, MockTransport

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
INPUTS = {"text": "a learner's private answer"}
FUNCTION = "shared.hosted_spend_usd()"
COUNT = "shared.hosted_unreconciled_attempts()"
PROBE = "spend_probe_role"  # may call the function (like grading_app after the grant)
OTHER = "spend_other_role"  # may not

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def meta(provider: str, cost: float | None, model: str = "m") -> dict[str, Any]:
    return {
        "provider": provider,
        "model": model,
        "input_tokens": None if cost is None else 10,
        "output_tokens": None if cost is None else 5,
        "latency_ms": 40,
        "cost_estimate": cost,
        "prompt_version": "v1",
    }


@pytest.fixture(scope="module")
def migrations() -> list[Any]:
    from db_migrate.discovery import discover

    return [m for m in discover(ROOT) if m.area == "shared"]


@pytest.fixture(scope="module")
def database(migrations: list[Any]) -> Iterator[Any]:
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
        for migration in migrations:
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        for role in (PROBE, OTHER):
            conn.execute(f"DROP OWNED BY {role}")  # noqa: S608 - our own fixed names
            conn.execute(f"DROP ROLE IF EXISTS {role}")  # noqa: S608
        for migration in reversed(migrations):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    database.execute("DELETE FROM shared.model_calls")
    database.execute("DELETE FROM shared.hosted_reconciliation")
    return database


Outcome = Literal["ok", "invalid_output", "provider_error", "invalid_meta"]


def add(db: Any, provider: str, cost: float | None, outcome: Outcome = "ok") -> None:
    PostgresCallLogger(db).record(
        CallRecord("grade_draft", 1, outcome, meta(provider, cost))
    )


def spent(db: Any) -> Decimal:
    value: Decimal = db.execute(f"SELECT {FUNCTION}").fetchone()[0]  # noqa: S608
    return value


# --- the migration --------------------------------------------------------------------------------


def test_the_migration_goes_up_down_and_up_again(
    db: Any, migrations: list[Any]
) -> None:
    # by name: a later shared migration may be newer than this one
    spend = next(m for m in migrations if "hosted_spend" in m.name)
    db.execute(spend.down_sql)
    assert db.execute(f"SELECT to_regprocedure('{FUNCTION}')").fetchone() == (None,)  # noqa: S608
    db.execute(spend.up_sql)
    assert db.execute(f"SELECT to_regprocedure('{FUNCTION}')").fetchone() != (None,)  # noqa: S608


def test_the_function_runs_with_the_owners_rights_and_a_fixed_search_path(
    db: Any,
) -> None:
    secdef, config = db.execute(
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = to_regprocedure(%s)",
        (FUNCTION,),
    ).fetchone()
    assert secdef is True
    assert config == ["search_path=pg_catalog, pg_temp"]


# --- the sum --------------------------------------------------------------------------------------


def test_an_empty_log_is_zero_spend(db: Any) -> None:
    assert spent(db) == 0


def test_only_hosted_rows_are_summed(db: Any) -> None:
    add(db, "hosted", 0.25)
    add(db, "hosted", 0.5)
    # Real local and fake rows cost 0; a cost here proves the filter, not the zero.
    add(db, "local", 9.0)
    add(db, "fake", 7.0)
    assert spent(db) == Decimal("0.75")


def test_a_hosted_row_with_unknown_cost_adds_nothing_to_the_sum(db: Any) -> None:
    add(db, "hosted", 0.25)
    add(db, "hosted", None, outcome="provider_error")
    assert spent(db) == Decimal("0.25")


def test_a_failed_attempt_that_was_billed_counts(db: Any) -> None:
    add(db, "hosted", 0.1, outcome="invalid_output")
    add(db, "hosted", 0.1, outcome="ok")
    assert spent(db) == Decimal("0.2")


def test_the_source_returns_the_sum_as_a_float(db: Any) -> None:
    add(db, "hosted", 0.25)
    value = PostgresSpendSource(db).hosted_spend_usd()
    assert value == 0.25 and isinstance(value, float)


# --- unknown-cost attempts (review on #586) ------------------------------------------------------


def unreconciled(db: Any) -> int:
    value: int = db.execute(f"SELECT {COUNT}").fetchone()[0]  # noqa: S608
    return value


def test_no_unknown_cost_attempts_is_zero(db: Any) -> None:
    add(db, "hosted", 0.25)
    assert unreconciled(db) == 0


def test_only_hosted_rows_with_no_cost_are_counted(db: Any) -> None:
    add(db, "hosted", None, outcome="provider_error")
    add(db, "hosted", None, outcome="invalid_meta")
    add(db, "hosted", 0.1)
    add(db, "local", None, outcome="provider_error")
    add(db, "fake", None, outcome="provider_error")
    assert unreconciled(db) == 2


def test_the_guard_refuses_every_call_while_an_unknown_cost_attempt_is_unreconciled(
    db: Any, registry: TaskRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_PROVIDER", "hosted")
    monkeypatch.setenv("MODEL_BUDGET_USD", "10")
    add(db, "hosted", None, outcome="provider_error")
    transport = MockTransport(TransportReply('{"echo": "ok"}', 10, 5))
    provider = HostedProvider(model="m", transport=transport, prices=TEST_PRICES)
    with pytest.raises(UnreconciledSpend):
        run(
            "example_echo",
            INPUTS,
            ECHO_OUTPUT,
            provider=provider,
            registry=registry,
            logger=PostgresCallLogger(db),
            spend_source=PostgresSpendSource(db),
        )
    assert transport.calls == []


def test_a_reconciliation_lets_calls_through_again_and_only_older_attempts_are_cleared(
    db: Any,
) -> None:
    add(db, "hosted", None, outcome="provider_error")
    db.execute("INSERT INTO shared.hosted_reconciliation (note) VALUES ('checked')")
    assert unreconciled(db) == 0
    assert PostgresSpendSource(db).hosted_spend_usd() == 0.0
    db.execute("SELECT pg_sleep(0.01)")
    add(db, "hosted", None, outcome="provider_error")  # a later one counts again
    assert unreconciled(db) == 1
    with pytest.raises(UnreconciledSpend):
        PostgresSpendSource(db).hosted_spend_usd()


def test_a_service_role_cannot_write_or_read_the_reconciliation_table(
    db: Any, roles: None
) -> None:
    for sql in (
        "INSERT INTO shared.hosted_reconciliation (note) VALUES ('x')",
        "SELECT * FROM shared.hosted_reconciliation",
        "DELETE FROM shared.hosted_reconciliation",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):  # type: ignore[union-attr]
            as_role(db, PROBE, sql)


def test_the_count_function_is_security_definer_and_not_callable_without_the_grant(
    db: Any, roles: None
) -> None:
    secdef, config = db.execute(
        "SELECT prosecdef, proconfig FROM pg_proc WHERE oid = to_regprocedure(%s)",
        (COUNT,),
    ).fetchone()
    assert secdef is True and config == ["search_path=pg_catalog, pg_temp"]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # type: ignore[union-attr]
        as_role(db, OTHER, f"SELECT {COUNT}")  # noqa: S608


# --- who may call it ------------------------------------------------------------------------------


@pytest.fixture
def roles(database: Any) -> Iterator[None]:
    for role in (PROBE, OTHER):
        database.execute(f"DROP OWNED BY {role}") if database.execute(  # noqa: S608
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
        ).fetchone() else None
        database.execute(f"DROP ROLE IF EXISTS {role}")  # noqa: S608
        database.execute(f"CREATE ROLE {role}")  # noqa: S608
        database.execute(f"GRANT USAGE ON SCHEMA shared TO {role}")  # noqa: S608
        database.execute(f"GRANT INSERT ON shared.model_calls TO {role}")  # noqa: S608
        database.execute(f"GRANT SELECT (id) ON shared.model_calls TO {role}")  # noqa: S608
    database.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO {PROBE}")  # noqa: S608
    database.execute(f"GRANT EXECUTE ON FUNCTION {COUNT} TO {PROBE}")  # noqa: S608
    yield
    database.execute("RESET ROLE")


def as_role(db: Any, role: str, sql: str) -> Any:
    db.execute(f"SET ROLE {role}")  # noqa: S608
    try:
        return db.execute(sql).fetchall()
    finally:
        db.execute("RESET ROLE")


def test_a_granted_role_gets_the_sum_but_still_cannot_read_the_costs(
    db: Any, roles: None
) -> None:
    add(db, "hosted", 0.25)
    assert as_role(db, PROBE, f"SELECT {FUNCTION}") == [(Decimal("0.25"),)]  # noqa: S608
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # type: ignore[union-attr]
        as_role(db, PROBE, "SELECT cost_estimate FROM shared.model_calls")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # type: ignore[union-attr]
        as_role(
            db, PROBE, "UPDATE shared.model_calls SET outcome = outcome WHERE false"
        )


def test_a_role_without_the_grant_cannot_call_it(db: Any, roles: None) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # type: ignore[union-attr]
        as_role(db, OTHER, f"SELECT {FUNCTION}")  # noqa: S608


# --- the guard end to end -------------------------------------------------------------------------


def hosted(transport: MockTransport) -> HostedProvider:
    return HostedProvider(model="m", transport=transport, prices=TEST_PRICES)


def call(registry: TaskRegistry, transport: MockTransport) -> Any:
    return run(
        "example_echo",
        INPUTS,
        ECHO_OUTPUT,
        provider=hosted(transport),
        registry=registry,
    )


@pytest.fixture
def service(db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_PROVIDER", "hosted")
    monkeypatch.setenv("MODEL_BUDGET_USD", "1")
    configure_call_logger(PostgresCallLogger(db))
    configure_spend_source(PostgresSpendSource(db))


def test_a_hosted_call_is_refused_once_the_recorded_spend_reaches_the_cap(
    db: Any, registry: TaskRegistry, service: None
) -> None:
    add(db, "hosted", 1.0)
    transport = MockTransport(TransportReply('{"echo": "ok"}', 10, 5))
    with pytest.raises(BudgetExceeded):
        call(registry, transport)
    assert transport.calls == []


def test_a_hosted_call_under_the_cap_is_sent_and_its_cost_counts_next_time(
    db: Any, registry: TaskRegistry, service: None
) -> None:
    add(db, "hosted", 0.5)
    transport = MockTransport(TransportReply('{"echo": "ok"}', 1_000_000, 0))
    result = call(
        registry, transport
    )  # costs 1,000,000 tokens x $0.1 per million = $0.10
    assert result.data == {"echo": "ok"}
    assert spent(db) == Decimal("0.6")

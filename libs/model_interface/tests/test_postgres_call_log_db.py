"""shared.model_calls and PostgresCallLogger on PostgreSQL 16 (PRD B5.3; grading design §5.2).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared migrations are applied with the shared runner's discovery and reverted at the end. Model
calls use the fake provider. Test data only.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from model_interface import ModelError, PostgresCallLogger, configure_call_logger
from model_interface.call_log import CallRecord
from model_interface.errors import InvalidOutput
from model_interface.providers import FakeProvider, get_provider
from model_interface.registry import TaskRegistry
from model_interface.runner import run

from .echo_task import ECHO_OUTPUT
from .test_postgres_call_log import MODEL_META, SPEECH_META

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
INPUTS = {"text": "a learner's private answer"}
# Design §5.2: metadata only. A new column needs this list, the design and the data map changed.
COLUMNS = {
    "id", "kind", "task", "attempt", "outcome", "provider", "model", "latency_ms",
    "cost_estimate", "input_tokens", "output_tokens", "prompt_version", "duration_s", "created_at",
}  # fmt: skip

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    from db_migrate.discovery import discover

    assert psycopg is not None
    shared = [m for m in discover(ROOT) if m.area == "shared"]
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
        for migration in shared:
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        for migration in reversed(shared):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    database.execute("DELETE FROM shared.model_calls")
    return database


@pytest.fixture
def fake(fake_env: None) -> FakeProvider:
    shared = get_provider()
    assert isinstance(shared, FakeProvider)
    return shared


def rows(db: Any) -> list[tuple[Any, ...]]:
    found: list[tuple[Any, ...]] = db.execute(
        "SELECT kind, task, attempt, outcome, provider, model, latency_ms, cost_estimate, "
        "input_tokens, output_tokens, prompt_version, duration_s FROM shared.model_calls "
        "ORDER BY created_at, attempt"
    ).fetchall()
    return found


def test_the_table_has_metadata_columns_only(db: Any) -> None:
    found = db.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'shared' AND table_name = 'model_calls'"
    ).fetchall()
    assert {name for (name,) in found} == COLUMNS


def test_model_and_speech_records_land_with_their_own_fields(db: Any) -> None:
    logger = PostgresCallLogger(db)
    model_id = logger.record(CallRecord("grade_draft", 1, "ok", MODEL_META))
    logger.record(CallRecord("transcribe", 1, "ok", SPEECH_META, "speech"))
    assert rows(db) == [
        ("model", "grade_draft", 1, "ok", "local", "m", 40, 0, 12, 3, "v1", None),
        (
            "speech",
            "transcribe",
            1,
            "ok",
            "local",
            "s",
            900,
            None,
            None,
            None,
            None,
            61.5,
        ),
    ]
    assert db.execute(
        "SELECT count(*) FROM shared.model_calls WHERE id = %s", (model_id,)
    ).fetchone() == (1,)


def test_every_attempt_of_a_run_is_logged_also_the_failed_one(
    db: Any, registry: TaskRegistry, fake: FakeProvider
) -> None:
    configure_call_logger(PostgresCallLogger(db))
    fake.add_response("example_echo", INPUTS, "not json", {"echo": "ok"})
    result = run("example_echo", INPUTS, ECHO_OUTPUT, registry=registry)
    assert [(r[2], r[3], r[4]) for r in rows(db)] == [
        (1, "invalid_output", "fake"),
        (2, "ok", "fake"),
    ]
    # The result names its own row: the successful attempt, not the failed one.
    assert db.execute(
        "SELECT attempt, outcome FROM shared.model_calls WHERE id = %s",
        (result.call_id,),
    ).fetchone() == (2, "ok")
    assert "private" not in repr(
        db.execute("SELECT * FROM shared.model_calls").fetchall()
    )


def test_a_run_that_fails_twice_is_logged_twice_and_raises(
    db: Any, registry: TaskRegistry, fake: FakeProvider
) -> None:
    configure_call_logger(PostgresCallLogger(db))
    fake.add_response("example_echo", INPUTS, "not json")
    with pytest.raises(InvalidOutput):
        run("example_echo", INPUTS, ECHO_OUTPUT, registry=registry)
    assert [r[3] for r in rows(db)] == ["invalid_output", "invalid_output"]


@pytest.mark.parametrize(
    "record",
    [
        CallRecord("grade_draft", 1, "ok", {**MODEL_META, "prompt_version": None}),
        CallRecord("grade_draft", 1, "ok", {**MODEL_META, "input_tokens": -1}),
        CallRecord("grade_draft", 0, "ok", MODEL_META),
        CallRecord("grade_draft", 1, "timeout", MODEL_META),  # type: ignore[arg-type]
        CallRecord("grade_draft", 1, "ok", {**MODEL_META, "provider": "other"}),
        CallRecord("Grade Draft", 1, "ok", MODEL_META),
    ],
    ids=[
        "model row without prompt version",
        "negative tokens",
        "attempt 0",
        "unknown outcome",
        "unknown provider",
        "bad task name",
    ],  # fmt: skip
)
def test_the_table_refuses_a_record_that_breaks_b5(db: Any, record: CallRecord) -> None:
    with pytest.raises(ModelError):
        PostgresCallLogger(db).record(record)
    assert rows(db) == []


def test_a_record_is_never_changed(db: Any) -> None:
    PostgresCallLogger(db).record(CallRecord("grade_draft", 1, "ok", MODEL_META))
    with pytest.raises(psycopg.errors.RaiseException):  # type: ignore[union-attr]
        db.execute("UPDATE shared.model_calls SET cost_estimate = 99")
    db.execute("DELETE FROM shared.model_calls")  # deleting stays possible (retention)
    assert rows(db) == []


@pytest.mark.parametrize(
    ("kind", "tokens", "prompt", "duration"),
    [("speech", 5, None, 1.0), ("speech", None, "v1", 1.0), ("model", 5, "v1", 1.0)],
    ids=[
        "speech row with tokens",
        "speech row with a prompt",
        "model row with audio length",
    ],
)
def test_the_table_itself_keeps_model_and_speech_rows_apart(
    db: Any, kind: str, tokens: int | None, prompt: str | None, duration: float
) -> None:
    """The logger never sends these; the table refuses them from any other writer too."""
    with pytest.raises(psycopg.errors.CheckViolation):  # type: ignore[union-attr]
        db.execute(
            "INSERT INTO shared.model_calls (kind, task, attempt, outcome, provider, latency_ms, "
            "input_tokens, prompt_version, duration_s) VALUES (%s, 't', 1, 'ok', 'local', 1, %s, %s, %s)",
            (kind, tokens, prompt, duration),
        )

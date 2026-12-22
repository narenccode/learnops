"""The Grading draft worker and the bench set the hosted spend source (design §4.2).

No database: the connection is a fake that is never asked anything, because no model is called.
A service that forgot to set the source would have every hosted call refused (SpendSourceMissing),
so this test keeps the line from being dropped. Test data only.
"""

from __future__ import annotations

import io
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from model_interface import PostgresSpendSource
from model_interface import budget

from grading import worker
from grading.bench import cli as bench_cli


class FakeConnection:
    """Stands in for an autocommit connection; every query answers nothing."""

    def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("no query is expected: no model was called")

    def close(self) -> None:
        pass


def connect(_url: str) -> FakeConnection:
    return FakeConnection()


@pytest.fixture(autouse=True)
def forget_the_source() -> Iterator[None]:
    budget.reset_spend_source()
    yield
    budget.reset_spend_source()


def configured() -> object | None:
    return budget._configured  # noqa: SLF001 - the one place a test may look


def test_the_draft_worker_sets_a_postgres_spend_source_when_it_starts() -> None:
    stop = threading.Event()
    stop.set()  # the loop ends at once
    env = {
        "GRADING_DATABASE_URL": "postgresql://placeholder",
        "MODEL_PROVIDER": "local",
    }
    worker.main(
        ["draft"],
        environ=env,
        connect=connect,
        out=io.StringIO(),
        err=io.StringIO(),
        stop=stop,
    )
    assert isinstance(configured(), PostgresSpendSource)


def test_the_bench_sets_a_postgres_spend_source_before_it_calls_a_model() -> None:
    env = {"GRADING_DATABASE_URL": "postgresql://placeholder"}
    assert bench_cli._logger_ready(env, connect, io.StringIO()) is True  # noqa: SLF001
    assert isinstance(configured(), PostgresSpendSource)


def test_a_database_that_is_down_stops_the_bench_and_sets_nothing() -> None:
    def down(_url: str) -> FakeConnection:
        raise OSError("connection to 10.0.0.9 refused")

    err = io.StringIO()
    env = {"GRADING_DATABASE_URL": "postgresql://placeholder"}
    assert bench_cli._logger_ready(env, down, err) is False  # noqa: SLF001
    assert configured() is None
    assert "10.0.0.9" not in err.getvalue()

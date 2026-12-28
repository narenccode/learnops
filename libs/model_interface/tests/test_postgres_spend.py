"""PostgresSpendSource with a fake connection (design §4.2): no database needed.

The real function is tested on PostgreSQL in test_spend_db.py. Here: what the source asks, what it
returns, and that a spend that cannot be read refuses the call and never lets it through.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from model_interface import SpendUnavailable, UnreconciledSpend
from model_interface.call_log import InMemoryCallLogger
from model_interface.errors import ModelError
from model_interface.postgres_spend import (
    QUERY,
    UNRECONCILED_QUERY,
    PostgresSpendSource,
)
from model_interface.providers import HostedProvider, TransportReply
from model_interface.registry import TaskRegistry
from model_interface.runner import run

from .echo_task import ECHO_OUTPUT
from .mock_transport import TEST_PRICES, MockTransport

INPUTS = {"text": "a learner's private answer"}


class Cursor:
    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._row


class Connection:
    """Answers the spend query with one fixed row (or raises) and the count of unreconciled attempts
    with another, and remembers what it was asked."""

    def __init__(
        self,
        row: tuple[Any, ...] | None = None,
        error: Exception | None = None,
        unreconciled: tuple[Any, ...] | None = (0,),
    ):
        self.row = row
        self.error = error
        self.unreconciled = unreconciled
        self.queries: list[tuple[str, Any]] = []

    def execute(self, query: str, params: Any = None) -> Cursor:
        self.queries.append((query, params))
        if self.error is not None:
            raise self.error
        return Cursor(self.unreconciled if query == UNRECONCILED_QUERY else self.row)


def test_it_calls_the_one_function_and_returns_dollars_as_a_float() -> None:
    connection = Connection((Decimal("1.2500"),))
    spent = PostgresSpendSource(connection).hosted_spend_usd()
    assert spent == 1.25 and isinstance(spent, float)
    assert connection.queries == [(UNRECONCILED_QUERY, None), (QUERY, None)]
    assert QUERY == "SELECT shared.hosted_spend_usd()"
    assert UNRECONCILED_QUERY == "SELECT shared.hosted_unreconciled_attempts()"


def test_zero_spend_is_zero() -> None:
    assert PostgresSpendSource(Connection((Decimal(0),))).hosted_spend_usd() == 0.0


def test_a_failing_read_raises_spend_unavailable_with_no_database_text() -> None:
    secret = "connection to 10.0.0.9 refused for user grading_app"
    source = PostgresSpendSource(Connection(error=RuntimeError(secret)))
    with pytest.raises(SpendUnavailable) as caught:
        source.hosted_spend_usd()
    assert secret not in str(caught.value) and "10.0.0.9" not in str(caught.value)
    assert "RuntimeError" in str(
        caught.value
    )  # the error type only, as the call logger does
    assert isinstance(caught.value, ModelError)


@pytest.mark.parametrize(
    "row",
    [
        None,
        (None,),
        (Decimal("-0.01"),),
        (Decimal("NaN"),),
        (Decimal("Infinity"),),
        ("abc",),
    ],
    ids=["no row", "null", "negative", "nan", "infinity", "not a number"],
)
def test_an_answer_that_is_not_a_spend_is_refused_not_trusted(row: Any) -> None:
    with pytest.raises(SpendUnavailable):
        PostgresSpendSource(Connection(row)).hosted_spend_usd()


def test_unreconciled_unknown_cost_attempts_refuse_the_call_and_nothing_is_sent(
    registry: TaskRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_PROVIDER", "hosted")
    transport = MockTransport(TransportReply('{"echo": "ok"}', 10, 5))
    provider = HostedProvider(model="m", transport=transport, prices=TEST_PRICES)
    source = PostgresSpendSource(Connection((Decimal(0),), unreconciled=(2,)))
    with pytest.raises(UnreconciledSpend) as caught:
        run(
            "example_echo",
            INPUTS,
            ECHO_OUTPUT,
            provider=provider,
            registry=registry,
            logger=InMemoryCallLogger(),
            spend_source=source,
        )
    assert transport.calls == []
    assert "2 hosted attempt" in str(caught.value) and "provider's bill" in str(
        caught.value
    )
    assert isinstance(caught.value, ModelError)


@pytest.mark.parametrize(
    "row",
    [None, (None,), (-1,), (Decimal("1.5"),), ("2",)],
    ids=["no row", "null", "negative", "fraction", "text"],
)
def test_a_count_that_is_not_a_count_is_refused_not_trusted(row: Any) -> None:
    with pytest.raises(SpendUnavailable):
        PostgresSpendSource(
            Connection((Decimal(0),), unreconciled=row)
        ).hosted_spend_usd()


def test_a_call_is_not_sent_when_the_spend_cannot_be_read(
    registry: TaskRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_PROVIDER", "hosted")
    transport = MockTransport(TransportReply('{"echo": "ok"}', 10, 5))
    provider = HostedProvider(model="m", transport=transport, prices=TEST_PRICES)
    source = PostgresSpendSource(Connection(error=RuntimeError("down")))
    with pytest.raises(SpendUnavailable):
        run(
            "example_echo",
            INPUTS,
            ECHO_OUTPUT,
            provider=provider,
            registry=registry,
            logger=InMemoryCallLogger(),
            spend_source=source,
        )
    assert transport.calls == []  # fail closed: nothing was sent

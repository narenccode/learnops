"""The spend source for the hosted budget guard, read from shared.model_calls (design §4.2).

`PostgresSpendSource` calls `shared.hosted_spend_usd()`, which sums the cost of every recorded hosted
attempt. The service's account cannot read `cost_estimate` itself (it may only insert call records);
the function runs with the owner's rights and returns that one number, so the guard can read the
total and nothing else.

Like `PostgresCallLogger` it takes the caller's connection and reads no environment. Give it an
autocommit connection of its own, so the total is read from what is committed, not from the
caller's open transaction.

It fails closed: a spend that cannot be read, or an answer that is not a spend, raises
`SpendUnavailable` and `run()` sends nothing. The error names the error type only, never the
database's text, which can hold a connection string.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Protocol

from . import messages
from .errors import SpendUnavailable, UnreconciledSpend

# One call, no parameters; the sum is computed in the database.
QUERY = "SELECT shared.hosted_spend_usd()"
# Hosted attempts with an unknown cost since the last reconciliation (shared migration 0004).
UNRECONCILED_QUERY = "SELECT shared.hosted_unreconciled_attempts()"


class Connection(Protocol):
    """What the source needs from a database connection (a psycopg `Connection` fits)."""

    def execute(self, query: str, params: Sequence[Any] | None = None) -> Any: ...


class PostgresSpendSource:
    """Reads the recorded hosted spend, in US dollars, on `connection`."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def hosted_spend_usd(self) -> float:
        # Unknown-cost attempts first: they may have been billed with no cost on record, so while any
        # is unreconciled every hosted call is refused (review on #586).
        count = self._read(UNRECONCILED_QUERY)
        if count != int(count) or count < 0:
            raise SpendUnavailable(messages.SPEND_NOT_A_NUMBER)
        if count > 0:
            raise UnreconciledSpend(
                messages.SPEND_UNRECONCILED.format(count=int(count))
            )
        spent = self._read(QUERY)
        if spent < 0:
            raise SpendUnavailable(messages.SPEND_NOT_A_NUMBER)
        return spent

    def _read(self, query: str) -> float:
        try:
            answer = self._connection.execute(query).fetchone()
        except Exception as error:
            # `from None`: the database's text can hold a connection string or a value.
            raise SpendUnavailable(
                messages.SPEND_UNAVAILABLE.format(error=type(error).__name__)
            ) from None
        value = answer[0] if answer else None
        # The function never returns NULL, so NULL or anything else odd means the migration is
        # missing or changed: refuse the call rather than treat it as "nothing spent".
        if isinstance(value, bool) or not isinstance(value, (Decimal, int, float)):
            raise SpendUnavailable(messages.SPEND_NOT_A_NUMBER)
        number = float(value)
        if not math.isfinite(number):
            raise SpendUnavailable(messages.SPEND_NOT_A_NUMBER)
        return number

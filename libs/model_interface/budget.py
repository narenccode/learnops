"""The hosted spend-cap guard (design §4.2; PRD A15.5).

Before a hosted call is sent, run() asks a SpendSource for the hosted spend recorded so far and
refuses with BudgetExceeded when that spend, plus what calls already running in this process may still
cost, plus the most THIS call can cost (its ceiling), would pass MODEL_BUDGET_USD. Nothing is sent
then, so nothing is billed. Local and fake calls are never checked: they bill nothing.

The ceiling is the call's worst case (HostedProvider.max_cost_usd): the bytes of the text the
transports send (request_text.py) plus a framing allowance, priced as input, plus the most the model
may write. The allowance is not a measurement (README). Calls running at the same time in this process each reserve their ceiling
until their cost is recorded. Other processes' running calls are not seen, so spend can pass the cap
by at most one ceiling for each OTHER process with a call running at that moment; a reservation in the
database is a later change (README). A provider with no prices has no ceiling, and the call is
refused with CostCeilingUnknown before anything is sent (runner.py): an unknown ceiling is never 0.

A service configures a source that reads shared.model_calls (the PostgreSQL one is a later change).
In a test run (LEARNOPS_ENV=test) with none configured, an in-memory source starting at zero is
used; anywhere else, including with LEARNOPS_ENV unset, there is none and the call is refused.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

from . import messages
from .call_log import is_test_run
from .config import ConfigError
from .errors import BudgetExceeded, SpendSourceMissing


class SpendSource(Protocol):
    def hosted_spend_usd(self) -> float:
        """The hosted cost recorded so far, in US dollars. Calls with an unknown cost add nothing."""
        ...


@dataclass
class InMemorySpendSource:
    """For tests. It does not read shared.model_calls."""

    spent: float = 0.0

    def hosted_spend_usd(self) -> float:
        return self.spent


_configured: SpendSource | None = None


def configure_spend_source(source: SpendSource) -> None:
    """Set the source every hosted call checks. InMemorySpendSource is refused outside a test run."""
    global _configured
    if isinstance(source, InMemorySpendSource) and not is_test_run():
        raise ConfigError(messages.IN_MEMORY_SPEND_TEST_ONLY)
    _configured = source


def reset_spend_source() -> None:
    """Forget the configured source. For tests only, so it is not exported by model_interface."""
    global _configured
    _configured = None


def resolve_spend_source(source: SpendSource | None) -> SpendSource:
    """The source for one call. Passing one is for test runs only."""
    if source is not None:
        if is_test_run() or source is _configured:
            return source
        raise ConfigError(messages.SPEND_SOURCE_NOT_CONFIGURED)
    if _configured is not None:
        return _configured
    if is_test_run():
        return InMemorySpendSource()
    raise SpendSourceMissing(messages.NO_SPEND_SOURCE)


_lock = threading.Lock()
_in_flight = 0.0  # the ceilings of the calls running now in this process


def check_budget(
    source: SpendSource, cap: float, ceiling: float = 0.0, in_flight: float = 0.0
) -> None:
    """Raise BudgetExceeded when the recorded spend, the running calls' ceilings and this call's ceiling
    would pass the cap. With no ceiling and nothing running this is "has the spend reached the cap"."""
    spent = source.hosted_spend_usd()
    if spent >= cap:
        raise BudgetExceeded(messages.BUDGET_EXCEEDED.format(spent=spent, cap=cap))
    if spent + in_flight + ceiling > cap:
        raise BudgetExceeded(
            messages.BUDGET_WOULD_BE_PASSED.format(
                spent=spent, in_flight=in_flight, ceiling=ceiling, cap=cap
            )
        )


@contextmanager
def reserved(source: SpendSource, cap: float, ceiling: float) -> Iterator[None]:
    """Check the budget and hold the call's ceiling until the block ends, so calls running at the same
    time in this process cannot each pass a check that their sum would fail. The block includes the
    logging of the call, so its recorded cost is read before the reservation is dropped."""
    global _in_flight
    with _lock:  # the read of the spend and the reservation are one step
        check_budget(source, cap, ceiling, _in_flight)
        _in_flight += ceiling
    try:
        yield
    finally:
        with _lock:
            _in_flight = max(0.0, _in_flight - ceiling)


def reset_reservations() -> None:
    """Forget every reservation. For tests only, so it is not exported by model_interface."""
    global _in_flight
    with _lock:
        _in_flight = 0.0

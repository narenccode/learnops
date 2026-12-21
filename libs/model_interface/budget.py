"""The hosted spend-cap guard (design §4.2; PRD A15.5).

Before a hosted call is sent, run() asks a SpendSource for the hosted spend recorded so far and
refuses with BudgetExceeded when it has reached MODEL_BUDGET_USD. Nothing is sent then, so nothing
is billed. Local and fake calls are never checked: they bill nothing.

The check is made on the spend already recorded, because the cost of the next call is not known
before it is sent. With several workers, spend can pass the cap by up to one call per worker running
at that moment. Documented, not hidden (README).

A service configures a source that reads shared.model_calls (the PostgreSQL one is a later change).
In a test run (LEARNOPS_ENV=test) with none configured, an in-memory source starting at zero is
used; anywhere else, including with LEARNOPS_ENV unset, there is none and the call is refused.
"""

from __future__ import annotations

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


def check_budget(source: SpendSource, cap: float) -> None:
    """Raise BudgetExceeded when the recorded hosted spend has reached the cap."""
    spent = source.hosted_spend_usd()
    if spent >= cap:
        raise BudgetExceeded(messages.BUDGET_EXCEEDED.format(spent=spent, cap=cap))

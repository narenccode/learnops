"""The spend-cap guard (design §4.2; PRD A15.5, FR-M-03).

A hosted call is refused before it is sent when the recorded hosted spend has reached MODEL_BUDGET_USD.
A local or fake call is never checked. A hosted call that cannot be priced is an error, because a cap
cannot be guarded on a cost that was not measured.
"""

from __future__ import annotations

import pytest

from model_interface.budget import (
    InMemorySpendSource,
    SpendSource,
    configure_spend_source,
    reset_spend_source,
    resolve_spend_source,
)
from model_interface.call_log import InMemoryCallLogger
from model_interface.config import ConfigError, Prices, budget_from_env, prices_from_env
from model_interface.errors import (
    BudgetExceeded,
    ProviderUnavailable,
    SpendSourceMissing,
)
from model_interface.providers import HostedProvider, LocalProvider, TransportReply
from model_interface.registry import TaskRegistry
from model_interface.runner import Result, run

from .echo_task import ECHO_OUTPUT
from .mock_transport import MockTransport

INPUTS = {"text": "a learner's private answer"}
PRICES = Prices(input_usd_per_m=0.15, output_usd_per_m=0.60)


class SequenceSource:
    """A spend source that answers with the next value each time it is asked."""

    def __init__(self, values: list[float]) -> None:
        self._values = list(values)

    def hosted_spend_usd(self) -> float:
        return self._values.pop(0)


@pytest.fixture(autouse=True)
def forget_spend_source() -> None:
    reset_spend_source()


def hosted(
    reply: TransportReply | None = None, prices: Prices | None = PRICES
) -> HostedProvider:
    transport = MockTransport(reply or TransportReply('{"echo": "ok"}', 10_000, 1_000))
    return HostedProvider(model="a-model", transport=transport, prices=prices)


def call(
    registry: TaskRegistry,
    provider: HostedProvider | LocalProvider,
    source: SpendSource | None,
    logger: InMemoryCallLogger | None = None,
) -> Result:
    return run(
        "example_echo",
        INPUTS,
        ECHO_OUTPUT,
        provider=provider,
        registry=registry,
        logger=logger or InMemoryCallLogger(),
        spend_source=source,
    )


@pytest.fixture
def test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_PROVIDER", "hosted")
    monkeypatch.setenv("MODEL_BUDGET_USD", "10")


# --- settings -------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["", "0", "-1", "abc", "nan", "inf"])
def test_a_budget_that_is_not_a_positive_number_is_refused(value: str) -> None:
    with pytest.raises(ConfigError, match="MODEL_BUDGET_USD"):
        budget_from_env({"MODEL_BUDGET_USD": value})


def test_a_missing_budget_is_refused_and_names_the_setting() -> None:
    with pytest.raises(ConfigError, match="MODEL_BUDGET_USD"):
        budget_from_env({})


def test_a_valid_budget_is_read_in_dollars() -> None:
    assert budget_from_env({"MODEL_BUDGET_USD": " 10.5 "}) == 10.5


def test_both_prices_are_required_together() -> None:
    with pytest.raises(ConfigError, match="MODEL_PRICE_OUTPUT_USD_PER_M"):
        prices_from_env({"MODEL_PRICE_INPUT_USD_PER_M": "0.15"})
    with pytest.raises(ConfigError, match="MODEL_PRICE_INPUT_USD_PER_M"):
        prices_from_env({"MODEL_PRICE_OUTPUT_USD_PER_M": "0.60"})


@pytest.mark.parametrize("value", ["-0.1", "abc", "nan", "inf"])
def test_a_price_that_is_not_a_non_negative_number_is_refused(value: str) -> None:
    with pytest.raises(ConfigError, match="MODEL_PRICE_INPUT_USD_PER_M"):
        prices_from_env(
            {"MODEL_PRICE_INPUT_USD_PER_M": value, "MODEL_PRICE_OUTPUT_USD_PER_M": "1"}
        )


def test_a_price_of_zero_is_allowed_for_a_free_model() -> None:
    prices = prices_from_env(
        {"MODEL_PRICE_INPUT_USD_PER_M": "0", "MODEL_PRICE_OUTPUT_USD_PER_M": "0"}
    )
    assert prices.cost(1_000_000, 1_000_000) == 0.0


def test_the_cost_of_a_call_is_tokens_times_the_price_per_million() -> None:
    # 10,000 in at $0.15 per million = $0.0015; 1,000 out at $0.60 per million = $0.0006.
    assert PRICES.cost(10_000, 1_000) == pytest.approx(0.0021)


# --- cost of a hosted call ------------------------------------------------------------------------


def test_a_hosted_call_reports_its_cost_from_the_tokens_and_prices(
    registry: TaskRegistry, test_env: None
) -> None:
    result = call(registry, hosted(), InMemorySpendSource())
    assert result.meta["cost_estimate"] == pytest.approx(0.0021)


def test_a_cost_the_transport_reports_wins_over_the_price_table(
    registry: TaskRegistry, test_env: None
) -> None:
    reply = TransportReply('{"echo": "ok"}', 10_000, 1_000, cost_estimate=0.5)
    result = call(registry, hosted(reply), InMemorySpendSource())
    assert result.meta["cost_estimate"] == 0.5


def test_a_hosted_call_with_no_reported_usage_is_an_error_and_is_logged_unknown(
    registry: TaskRegistry, test_env: None
) -> None:
    logger = InMemoryCallLogger()
    with pytest.raises(ProviderUnavailable):
        call(
            registry,
            hosted(TransportReply('{"echo": "ok"}')),
            InMemorySpendSource(),
            logger,
        )
    assert [r.outcome for r in logger.records] == ["provider_error"]
    assert logger.records[0].meta["cost_estimate"] is None  # unknown, never 0


# --- the guard ------------------------------------------------------------------------------------


def test_a_hosted_call_under_the_cap_is_sent(
    registry: TaskRegistry, test_env: None
) -> None:
    provider = hosted()
    result = call(registry, provider, InMemorySpendSource(spent=9.99))
    assert result.data == {"echo": "ok"}


def test_a_hosted_call_at_the_cap_is_refused_and_nothing_is_sent(
    registry: TaskRegistry, test_env: None
) -> None:
    provider = hosted()
    with pytest.raises(BudgetExceeded):
        call(registry, provider, InMemorySpendSource(spent=10.0))
    assert provider._wire.calls == []  # type: ignore[attr-defined]


def test_a_hosted_call_over_the_cap_is_refused(
    registry: TaskRegistry, test_env: None
) -> None:
    with pytest.raises(BudgetExceeded):
        call(registry, hosted(), InMemorySpendSource(spent=12.5))


def test_the_refusal_says_what_happened_and_what_to_do_and_holds_no_input(
    registry: TaskRegistry, test_env: None
) -> None:
    with pytest.raises(BudgetExceeded) as caught:
        call(registry, hosted(), InMemorySpendSource(spent=10.0))
    text = str(caught.value)
    assert "MODEL_BUDGET_USD" in text and "10" in text
    assert INPUTS["text"] not in text


def test_the_cap_is_checked_before_a_retry_too(
    registry: TaskRegistry, test_env: None
) -> None:
    """The first answer is invalid; by the time of the retry the spend has reached the cap."""
    transport = MockTransport(TransportReply("not json", 10_000, 1_000))
    provider = HostedProvider(model="a-model", transport=transport, prices=PRICES)
    with pytest.raises(BudgetExceeded):
        call(registry, provider, SequenceSource([9.999, 10.0]))
    assert len(transport.calls) == 1


def test_a_local_call_is_never_checked(
    registry: TaskRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_PROVIDER", "local")  # no MODEL_BUDGET_USD at all
    local = LocalProvider(
        url="http://ai.lab.invalid:11434",
        model="a-model",
        transport=MockTransport(TransportReply('{"echo": "ok"}')),
    )
    result = call(registry, local, InMemorySpendSource(spent=1_000_000.0))
    assert (
        result.meta["cost_estimate"] == 0.0
    )  # a local model bills nothing (decision 0001 #2)


def test_a_hosted_call_without_a_budget_setting_is_refused(
    registry: TaskRegistry, test_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MODEL_BUDGET_USD")
    provider = hosted()
    with pytest.raises(ConfigError, match="MODEL_BUDGET_USD"):
        call(registry, provider, InMemorySpendSource())
    assert provider._wire.calls == []  # type: ignore[attr-defined]


# --- where the spend comes from -------------------------------------------------------------------


def test_outside_a_test_run_there_is_no_default_spend_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run() resolves it before any call, so a service with none configured sends nothing."""
    monkeypatch.setenv("LEARNOPS_ENV", "lab")
    with pytest.raises(SpendSourceMissing):
        resolve_spend_source(None)
    monkeypatch.delenv("LEARNOPS_ENV")  # unset counts as "not test", as everywhere
    with pytest.raises(SpendSourceMissing):
        resolve_spend_source(None)


def test_in_a_test_run_the_default_spend_source_starts_at_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    assert resolve_spend_source(None).hosted_spend_usd() == 0.0


def test_outside_a_test_run_a_passed_spend_source_must_be_the_configured_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "lab")
    with pytest.raises(ConfigError):
        resolve_spend_source(SequenceSource([0.0]))


def test_a_configured_spend_source_is_used_when_none_is_passed(
    registry: TaskRegistry, test_env: None
) -> None:
    configure_spend_source(InMemorySpendSource(spent=10.0))
    with pytest.raises(BudgetExceeded):
        call(registry, hosted(), None)


def test_an_in_memory_spend_source_cannot_be_configured_outside_a_test_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "lab")
    with pytest.raises(ConfigError):
        configure_spend_source(InMemorySpendSource())

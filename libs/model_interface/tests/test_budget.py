"""The spend-cap guard (design §4.2; PRD A15.5, FR-M-03).

A hosted call is refused before it is sent when the recorded hosted spend, the calls already running and the
most this call can cost would pass MODEL_BUDGET_USD.
A local or fake call is never checked. A hosted call that cannot be priced is an error, because a cap
cannot be guarded on a cost that was not measured.
"""

from __future__ import annotations

import threading

import pytest

from model_interface.budget import (
    InMemorySpendSource,
    SpendSource,
    configure_spend_source,
    clear_unreconciled,
    reserved,
    reset_reservations,
    reset_spend_source,
    resolve_spend_source,
    unreconciled_usd,
)
from model_interface.call_log import InMemoryCallLogger
from model_interface.config import ConfigError, Prices, budget_from_env, prices_from_env
from model_interface.errors import (
    BudgetExceeded,
    CostCeilingUnknown,
    InvalidOutput,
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
    reset_reservations()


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
        call(registry, provider, SequenceSource([9.9, 10.0]))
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


# --- the next call's cost counts (review of #586: $9.99 spent must not allow a $5 call) -------------

CAP = 10.0  # the cap the test_env fixture sets


def ceiling_of(provider: HostedProvider) -> float:
    from model_interface.providers.base import ProviderRequest

    request = ProviderRequest("example_echo", "p", "v1", INPUTS, ECHO_OUTPUT)
    value = provider.max_cost_usd(request)
    assert value is not None
    return value


def costly() -> HostedProvider:
    """Prices high enough that one worst-case call costs about $5 (4,096 output tokens)."""
    prices = Prices(
        input_usd_per_m=0.0, output_usd_per_m=1_200.0
    )  # input free: the ceiling is the output alone
    transport = MockTransport(TransportReply('{"echo": "ok"}', 100, 10))
    return HostedProvider(model="a-model", transport=transport, prices=prices)


def test_the_ceiling_is_the_sent_text_plus_the_framing_allowance_and_the_output_limit() -> (
    None
):
    from model_interface.config import MAX_OUTPUT_TOKENS
    from model_interface.providers.base import ProviderRequest
    from model_interface.request_text import FRAMING_ALLOWANCE_TOKENS, input_bytes

    provider = hosted()
    request = ProviderRequest("example_echo", "p", "v1", INPUTS, ECHO_OUTPUT)
    sent = input_bytes("p", INPUTS, ECHO_OUTPUT)
    expected = PRICES.cost(sent + FRAMING_ALLOWANCE_TOKENS, MAX_OUTPUT_TOKENS)
    assert provider.max_cost_usd(request) == pytest.approx(expected)
    assert hosted(prices=None).max_cost_usd is not None
    assert hosted(prices=None).max_cost_usd(None) is None  # type: ignore[arg-type]


def test_nine_ninety_nine_spent_does_not_allow_a_call_that_could_cost_five_dollars(
    registry: TaskRegistry, test_env: None
) -> None:
    provider = costly()
    assert 4.5 < ceiling_of(provider) < 5.5
    with pytest.raises(BudgetExceeded) as caught:
        call(registry, provider, InMemorySpendSource(spent=9.99))
    assert provider._wire.calls == []  # type: ignore[attr-defined]  # nothing was sent
    text = str(caught.value)
    assert (
        "could pass" in text
        and "MODEL_BUDGET_USD" in text
        and "Nothing was sent" in text
    )
    assert INPUTS["text"] not in text


def test_a_call_whose_worst_case_just_fits_is_sent(
    registry: TaskRegistry, test_env: None
) -> None:
    provider = costly()
    spent = (
        CAP - ceiling_of(provider) - 1e-9
    )  # a hair under, so float rounding cannot decide it
    assert call(registry, provider, InMemorySpendSource(spent=spent)).data == {
        "echo": "ok"
    }


def test_a_hosted_call_with_no_prices_is_refused_before_it_is_sent(
    registry: TaskRegistry, test_env: None
) -> None:
    """An unknown worst case is never treated as 0, even when the transport would report a cost."""
    provider = hosted(
        TransportReply('{"echo": "ok"}', 10, 10, cost_estimate=0.001), prices=None
    )
    logger = InMemoryCallLogger()
    with pytest.raises(CostCeilingUnknown) as caught:
        call(registry, provider, InMemorySpendSource(), logger)
    assert provider._wire.calls == []  # type: ignore[attr-defined]  # nothing was sent
    assert "MODEL_PRICE_INPUT_USD_PER_M" in str(caught.value)
    assert "Nothing was sent" in str(caught.value)
    assert logger.records == []


def test_a_running_call_holds_its_worst_case_against_the_cap(test_env: None) -> None:
    source = InMemorySpendSource(spent=0.0)
    with reserved(source, CAP, 6.0):
        with pytest.raises(BudgetExceeded) as caught:
            with reserved(source, CAP, 6.0):
                raise AssertionError("the second call must not start")
        assert "reserved" in str(caught.value)
        with reserved(source, CAP, 4.0):  # 6 + 4 fits exactly
            pass


def test_a_settled_attempt_drops_its_hold(test_env: None) -> None:
    source = InMemorySpendSource()
    with reserved(source, CAP, 9.0) as hold:
        hold.settle()  # its cost is in the call log
    assert unreconciled_usd() == 0.0
    with reserved(source, CAP, 9.0):  # fits again: nothing is still held
        pass


@pytest.mark.parametrize("fails", [False, True], ids=["no-cost-recorded", "error"])
def test_an_attempt_that_ends_without_its_cost_stays_charged_as_unreconciled(
    test_env: None, fails: bool
) -> None:
    source = InMemorySpendSource()
    try:
        with reserved(source, CAP, 6.0):
            if fails:
                raise RuntimeError("the request may have reached the provider")
    except RuntimeError:
        pass
    assert unreconciled_usd() == 6.0
    with pytest.raises(BudgetExceeded) as caught:
        with reserved(source, CAP, 6.0):
            raise AssertionError("must not start")
    assert "not recorded" in str(caught.value)
    clear_unreconciled()
    assert unreconciled_usd() == 0.0
    with reserved(source, CAP, 6.0):  # an operator checked the bill and cleared it
        pass


def dear(
    reply: TransportReply | None = None, error: Exception | None = None
) -> HostedProvider:
    """A worst-case call costs about $6.1 against the $10 cap, so two cannot both be allowed."""
    prices = Prices(input_usd_per_m=0.0, output_usd_per_m=1_500.0)
    return HostedProvider(
        model="a-model", transport=MockTransport(reply, error), prices=prices
    )


def test_a_call_with_no_usage_blocks_the_next_one_before_it_is_sent(
    registry: TaskRegistry, test_env: None
) -> None:
    """Review of #586: a sent request with no usage may have been billed; the spend does not show it."""
    first = dear(TransportReply('{"echo": "ok"}'))  # no token counts: unknown cost
    source = InMemorySpendSource()
    with pytest.raises(ProviderUnavailable):
        call(registry, first, source)
    assert len(first._wire.calls) == 1  # type: ignore[attr-defined]
    assert unreconciled_usd() > 6.0
    second = dear(TransportReply('{"echo": "ok"}', 10, 10))
    with pytest.raises(BudgetExceeded) as caught:
        call(registry, second, source)
    assert second._wire.calls == []  # type: ignore[attr-defined]  # refused before it was sent
    assert "not recorded" in str(caught.value) and "provider's bill" in str(
        caught.value
    )


def test_a_transport_error_after_the_request_may_have_been_sent_blocks_the_next_call(
    registry: TaskRegistry, test_env: None
) -> None:
    first = dear(error=TimeoutError("timed out waiting for the answer"))
    source = InMemorySpendSource()
    with pytest.raises(ProviderUnavailable):
        call(registry, first, source)
    second = dear(TransportReply('{"echo": "ok"}', 10, 10))
    with pytest.raises(BudgetExceeded):
        call(registry, second, source)
    assert second._wire.calls == []  # type: ignore[attr-defined]


def test_after_the_operator_clears_it_the_next_call_is_sent(
    registry: TaskRegistry, test_env: None
) -> None:
    source = InMemorySpendSource()
    with pytest.raises(ProviderUnavailable):
        call(registry, dear(TransportReply('{"echo": "ok"}')), source)
    clear_unreconciled()
    assert call(
        registry, dear(TransportReply('{"echo": "ok"}', 10, 10)), source
    ).data == {"echo": "ok"}


def test_attempts_whose_cost_is_logged_are_never_unreconciled(
    registry: TaskRegistry, test_env: None
) -> None:
    source = InMemorySpendSource()
    assert call(registry, dear(TransportReply('{"echo": "ok"}', 10, 10)), source).data
    assert unreconciled_usd() == 0.0
    with pytest.raises(
        InvalidOutput
    ):  # two answers that fail the schema, both logged with a cost
        call(registry, dear(TransportReply("not json", 10, 10)), source)
    assert unreconciled_usd() == 0.0


def test_two_calls_at_once_cannot_both_pass_a_check_their_sum_would_fail(
    registry: TaskRegistry, test_env: None
) -> None:
    """Both calls could cost about $5 against $0 spent and a $10 cap with $9 free after the first."""
    release, started = threading.Event(), threading.Event()

    class Slow:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def complete(self, **kwargs: object) -> TransportReply:
            self.calls.append(kwargs)
            started.set()
            release.wait(5)
            return TransportReply('{"echo": "ok"}', 100, 10)

    slow = Slow()
    prices = Prices(
        input_usd_per_m=1.0, output_usd_per_m=1_800.0
    )  # about $7.4 worst case
    provider = HostedProvider(model="a-model", transport=slow, prices=prices)
    source = InMemorySpendSource(spent=0.0)
    first = threading.Thread(target=lambda: call(registry, provider, source))
    first.start()
    assert started.wait(5)
    with pytest.raises(BudgetExceeded):  # the first call is still running
        call(registry, provider, source)
    assert len(slow.calls) == 1
    release.set()
    first.join(5)
    assert call(registry, provider, source).data == {
        "echo": "ok"
    }  # nothing is held any more

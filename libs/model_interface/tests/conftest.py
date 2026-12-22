"""Shared fixtures. The fake provider reads only the real process environment, so tests set it
with monkeypatch instead of passing a mapping."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from model_interface.budget import reset_reservations, reset_spend_source
from model_interface.call_log import reset_call_logger
from model_interface.providers import reset_provider
from model_interface.registry import TaskRegistry

from .echo_task import ECHO_INPUT, ECHO_OUTPUT

SETTINGS = (
    "LEARNOPS_ENV",
    "MODEL_ALLOW_FAKE",
    "MODEL_PROVIDER",
    "MODEL_NAME",
    "MODEL_LOCAL_URL",
    "MODEL_TIMEOUT_S",
    "MODEL_HOSTED_API_KEY",
    "MODEL_BUDGET_USD",
    "MODEL_PRICE_INPUT_USD_PER_M",
    "MODEL_PRICE_OUTPUT_USD_PER_M",
    "SPEECH_PROVIDER",
    "SPEECH_LOCAL_URL",
    "SPEECH_MODEL",
    "SPEECH_TIMEOUT_S",
    "SPEECH_CONNECT_TIMEOUT_S",
    "SPEECH_HOSTED_API_KEY",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Start every test with no provider settings, shared provider or configured logger."""
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    # A hosted call needs a cap; tests that are not about the cap use a high one. test_budget.py
    # sets and removes it itself.
    monkeypatch.setenv("MODEL_BUDGET_USD", "1000000")
    monkeypatch.setenv("MODEL_PRICE_INPUT_USD_PER_M", "0.1")
    monkeypatch.setenv("MODEL_PRICE_OUTPUT_USD_PER_M", "0.2")
    reset_provider()
    reset_call_logger()
    reset_spend_source()
    reset_reservations()
    yield
    reset_provider()
    reset_call_logger()
    reset_spend_source()
    reset_reservations()


@pytest.fixture
def fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_ALLOW_FAKE", "true")
    monkeypatch.setenv("MODEL_PROVIDER", "fake")


@pytest.fixture
def test_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Declares a test run, where injecting a provider or logger into run() is allowed."""
    monkeypatch.setenv("LEARNOPS_ENV", "test")


@pytest.fixture
def registry(test_run: None) -> TaskRegistry:
    """A private registry with the test-only example_echo task (never the shared one).

    Using it declares a test run. A test of a service sets LEARNOPS_ENV itself afterwards.
    """
    reg = TaskRegistry()
    reg.register("example_echo", ECHO_INPUT, ECHO_OUTPUT)
    return reg

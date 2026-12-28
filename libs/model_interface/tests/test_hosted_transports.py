"""The hosted transports (PRD B5.2; guide, 21 Dec 2026): Gemini, Groq, Mistral and OpenRouter, chosen by setting.

No test reaches a provider: each SDK client is a fake that records the request. The real SDKs are
imported only when a provider is chosen, so these tests need no SDK and no key.
"""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from typing import Any

import pytest

import model_interface.hosted_transports as hosted
from model_interface.config import ConfigError
from model_interface.errors import ProviderUnavailable
from model_interface.hosted_transports import (
    BadAnswerError,
    GeminiTransport,
    GroqTransport,
    MistralTransport,
    OpenRouterTransport,
    hosted_transport_from_env,
    vendor_from_env,
)
from model_interface.providers import HostedProvider, create_provider
from model_interface.providers.base import ProviderRequest
from model_interface.request_text import input_bytes

SCHEMA = {"type": "object", "properties": {"score": {"type": "number"}}}
INPUTS = {"answer": "Fictional test answer", "criterion": 1}
KEY = "test-only-key-0000"
CALL = {
    "model": "m-1",
    "prompt": "Grade it.",
    "inputs": INPUTS,
    "output_schema": SCHEMA,
    "timeout_s": 30.0,
}


class FakeGroq:
    def __init__(self, answer: Any = None, error: Exception | None = None) -> None:
        self.sent: dict[str, Any] = {}
        self.calls = 0
        self.error = error
        self.answer = answer or SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"score": 4}'))],
            usage=SimpleNamespace(prompt_tokens=120, completion_tokens=9),
        )
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request: Any) -> Any:
        self.calls += 1
        self.sent = request
        if self.error is not None:
            raise self.error
        return self.answer


class FakeGemini:
    def __init__(self, answer: Any = None, error: Exception | None = None) -> None:
        self.sent: dict[str, Any] = {}
        self.error = error
        self.answer = answer or SimpleNamespace(
            text='{"score": 5}',
            usage_metadata=SimpleNamespace(
                prompt_token_count=80, candidates_token_count=7
            ),
        )
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **request: Any) -> Any:
        self.sent = request
        if self.error is not None:
            raise self.error
        return self.answer


def _gemini(client: FakeGemini) -> GeminiTransport:
    return GeminiTransport(client, config_type=dict)


# --- the request each provider gets ----------------------------------------------------------


def test_groq_gets_one_json_request_with_the_prompt_inputs_and_schema() -> None:
    client = FakeGroq()
    reply = GroqTransport(client).complete(**CALL)  # type: ignore[arg-type]
    sent = client.sent
    assert (
        sent["model"] == "m-1" and sent["temperature"] == 0 and sent["stream"] is False
    )
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["timeout"] == 30.0
    system, user = sent["messages"]
    assert system["role"] == "system" and system["content"].startswith("Grade it.")
    assert json.dumps(SCHEMA, sort_keys=True) in system["content"]
    assert user == {"role": "user", "content": json.dumps(INPUTS, sort_keys=True)}
    assert (reply.text, reply.input_tokens, reply.output_tokens) == (
        '{"score": 4}',
        120,
        9,
    )
    assert reply.cost_estimate is None  # not reported, never 0


def test_gemini_gets_one_json_request_with_the_schema_and_a_time_limit() -> None:
    client = FakeGemini()
    reply = _gemini(client).complete(**CALL)  # type: ignore[arg-type]
    sent = client.sent
    assert sent["model"] == "m-1"
    assert sent["contents"] == json.dumps(INPUTS, sort_keys=True)
    config = sent["config"]
    assert config["system_instruction"].startswith("Grade it.")
    assert config["response_mime_type"] == "application/json"
    assert config["response_json_schema"] == SCHEMA
    assert config["temperature"] == 0
    # Milliseconds, and one attempt: the SDK never retries (one call = one request).
    assert config["http_options"] == {
        "timeout": 30000,
        "retry_options": {"attempts": 1},
    }
    assert (reply.text, reply.input_tokens, reply.output_tokens) == (
        '{"score": 5}',
        80,
        7,
    )
    assert reply.cost_estimate is None


@pytest.mark.parametrize(
    "usage", [None, SimpleNamespace(), SimpleNamespace(prompt_tokens=-1)]
)
def test_unreported_token_counts_are_none_never_zero(usage: Any) -> None:
    answer = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))], usage=usage
    )
    reply = GroqTransport(FakeGroq(answer)).complete(**CALL)  # type: ignore[arg-type]
    assert reply.input_tokens is None and reply.output_tokens is None


@pytest.mark.parametrize(
    "transport",
    [
        lambda: GroqTransport(FakeGroq(SimpleNamespace(choices=[], usage=None))),
        lambda: _gemini(FakeGemini(SimpleNamespace(text="", usage_metadata=None))),
    ],
    ids=["groq", "gemini"],
)
def test_an_answer_without_text_is_an_error(transport: Any) -> None:
    with pytest.raises(BadAnswerError):
        transport().complete(**CALL)


# --- failure: named, never sent elsewhere ----------------------------------------------------


def test_a_failed_provider_is_named_with_the_setting_to_change_and_nothing_else_is_tried() -> (
    None
):
    other = FakeGemini()
    failing = FakeGroq(
        error=RuntimeError(f"401 for key {KEY} at https://api.example.invalid")
    )
    provider = HostedProvider(
        model="m-1", transport=GroqTransport(failing), vendor="groq"
    )
    request = ProviderRequest(
        task="t",
        prompt="Grade it.",
        prompt_version="v1",
        inputs=INPUTS,
        output_schema=SCHEMA,
    )
    with pytest.raises(ProviderUnavailable) as caught:
        provider.complete(request)
    message = str(caught.value)
    assert "'groq'" in message and "MODEL_HOSTED_VENDOR" in message
    assert "RuntimeError" in message
    assert KEY not in message and "example.invalid" not in message
    assert caught.value.__cause__ is None
    assert other.sent == {}  # no other provider was called


# --- settings ---------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["", "openai", "fake", "mistral-ai"])
def test_an_unknown_or_missing_vendor_is_refused(value: str) -> None:
    with pytest.raises(
        ConfigError, match="MODEL_HOSTED_VENDOR.*gemini, groq, mistral, openrouter"
    ):
        vendor_from_env({"MODEL_HOSTED_VENDOR": value})


def test_a_missing_key_is_refused_before_any_sdk_is_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "groq", None)  # importing it would fail
    with pytest.raises(ConfigError, match="MODEL_HOSTED_API_KEY"):
        hosted_transport_from_env(
            {"MODEL_HOSTED_VENDOR": "groq", "MODEL_HOSTED_API_KEY": " "}
        )


@pytest.mark.parametrize("vendor", ["groq", "gemini", "mistral", "openrouter"])
def test_only_the_chosen_vendor_s_client_is_built_with_the_key(
    monkeypatch: pytest.MonkeyPatch, vendor: str
) -> None:
    built: list[tuple[str, str]] = []
    for name in ("groq", "gemini", "mistral", "openrouter"):
        monkeypatch.setattr(
            hosted, f"_{name}_client", lambda key, name=name: built.append((name, key))
        )
    chosen, transport = hosted_transport_from_env(
        {"MODEL_HOSTED_VENDOR": vendor.upper(), "MODEL_HOSTED_API_KEY": KEY}
    )
    assert chosen == vendor and built == [(vendor, KEY)]
    assert KEY not in repr(transport)


def test_create_provider_builds_the_chosen_hosted_provider_from_the_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_PROVIDER", "hosted")
    monkeypatch.setenv("MODEL_HOSTED_VENDOR", "gemini")
    monkeypatch.setenv("MODEL_HOSTED_API_KEY", KEY)
    monkeypatch.setenv("MODEL_NAME", "m-1")
    monkeypatch.setattr(hosted, "_gemini_client", lambda key: FakeGemini())
    provider = create_provider()
    assert provider.name == "hosted" and provider.model == "m-1"
    assert KEY not in repr(provider)


class _Types:
    """Stands in for `google.genai.types`: each type keeps the fields it was given."""

    class HttpRetryOptions(SimpleNamespace):
        pass

    class HttpOptions(SimpleNamespace):
        pass

    class GenerateContentConfig(SimpleNamespace):
        pass


def _fake_genai(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Puts a fake `google.genai` in sys.modules; returns the Client calls it saw."""
    made: list[dict[str, Any]] = []

    def client(**kwargs: Any) -> SimpleNamespace:
        made.append(kwargs)
        return SimpleNamespace()

    genai = SimpleNamespace(Client=client, types=_Types)
    monkeypatch.setitem(sys.modules, "google", SimpleNamespace(genai=genai))
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", _Types)
    return made


def test_the_gemini_client_is_built_with_retries_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _fake_genai(monkeypatch)
    hosted._gemini_client("k-test")
    (kwargs,) = made
    assert kwargs["api_key"] == "k-test"
    assert kwargs["http_options"].retry_options.attempts == 1


def test_each_gemini_request_carries_retries_off_in_the_sdk_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake_genai(monkeypatch)
    client = FakeGemini()
    GeminiTransport(client).complete(**CALL)  # type: ignore[arg-type]
    options = client.sent["config"].http_options
    assert isinstance(options, _Types.HttpOptions)
    assert isinstance(options.retry_options, _Types.HttpRetryOptions)
    assert options.retry_options.attempts == 1
    assert options.timeout == 30000


def test_the_real_sdk_accepts_retries_off() -> None:
    types = pytest.importorskip("google.genai.types")
    options = types.HttpOptions(
        timeout=1000, retry_options=types.HttpRetryOptions(attempts=1)
    )
    assert options.retry_options.attempts == 1


# --- Mistral and OpenRouter -------------------------------------------------------------------


class FakeMistral:
    def __init__(self, answer: Any = None) -> None:
        self.sent: dict[str, Any] = {}
        self.answer = answer or SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"score": 3}'))],
            usage=SimpleNamespace(prompt_tokens=70, completion_tokens=6),
        )
        self.chat = SimpleNamespace(complete=self._complete)

    def _complete(self, **request: Any) -> Any:
        self.sent = request
        return self.answer


NO_RETRY_STAND_IN = object()


def test_mistral_gets_one_json_request_with_retries_off_and_the_timeout_in_ms() -> None:
    client = FakeMistral()
    transport = MistralTransport(client, no_retry=NO_RETRY_STAND_IN)
    reply = transport.complete(**CALL)  # type: ignore[arg-type]
    sent = client.sent
    assert sent["model"] == "m-1" and sent["temperature"] == 0
    assert sent["random_seed"] == hosted.SEED and sent["stream"] is False
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["retries"] is NO_RETRY_STAND_IN and sent["timeout_ms"] == 30000
    system, user = sent["messages"]
    assert (
        system["role"] == "system"
        and json.dumps(SCHEMA, sort_keys=True) in system["content"]
    )
    assert user == {"role": "user", "content": json.dumps(INPUTS, sort_keys=True)}
    assert (reply.text, reply.input_tokens, reply.output_tokens) == (
        '{"score": 3}',
        70,
        6,
    )
    assert reply.cost_estimate is None and repr(transport) == "MistralTransport()"


def test_a_mistral_answer_without_text_is_an_error() -> None:
    empty = FakeMistral(SimpleNamespace(choices=[], usage=None))
    with pytest.raises(BadAnswerError):
        MistralTransport(empty, no_retry=NO_RETRY_STAND_IN).complete(**CALL)  # type: ignore[arg-type]


def test_openrouter_disables_provider_fallbacks_in_its_chat_request() -> None:
    groq, openrouter = FakeGroq(), FakeGroq()
    GroqTransport(groq).complete(**CALL)  # type: ignore[arg-type]
    reply = OpenRouterTransport(openrouter).complete(**CALL)  # type: ignore[arg-type]
    assert openrouter.sent.pop("extra_body") == {"provider": {"allow_fallbacks": False}}
    assert openrouter.sent == groq.sent and reply.text == '{"score": 4}'
    assert repr(OpenRouterTransport(openrouter)) == "OpenRouterTransport()"


def test_a_failed_openrouter_request_is_sent_once_with_provider_fallbacks_disabled() -> (
    None
):
    openrouter = FakeGroq(error=RuntimeError("provider unavailable"))
    with pytest.raises(RuntimeError, match="provider unavailable"):
        OpenRouterTransport(openrouter).complete(**CALL)  # type: ignore[arg-type]
    assert openrouter.calls == 1
    assert openrouter.sent["extra_body"] == {"provider": {"allow_fallbacks": False}}


def test_the_real_mistral_client_is_built_with_retries_off() -> None:
    pytest.importorskip("mistralai.client")
    client = hosted._mistral_client(KEY)
    assert client.sdk_configuration.retry_config.strategy == "none"
    retries = MistralTransport(client)._retries()
    assert retries.strategy == "none" and retries.retry_connection_errors is False


def test_the_real_openrouter_client_points_at_openrouter_with_retries_off() -> None:
    pytest.importorskip("openai")
    client = hosted._openrouter_client(KEY)
    assert str(client.base_url).rstrip("/") == hosted.OPENROUTER_BASE_URL
    assert client.max_retries == 0


# --- the spend guard prices what is really sent (review on #586) -------------------------------


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def test_the_estimate_covers_every_text_a_groq_style_request_sends() -> None:
    client = FakeGroq()
    GroqTransport(client).complete(**CALL)  # type: ignore[arg-type]
    sent = sum(_bytes(m["content"]) for m in client.sent["messages"])
    assert sent <= input_bytes(CALL["prompt"], INPUTS, SCHEMA)  # type: ignore[arg-type]


def test_the_estimate_covers_every_text_a_gemini_request_sends() -> None:
    client = FakeGemini()
    _gemini(client).complete(**CALL)  # type: ignore[arg-type]
    config = client.sent["config"]
    sent = (
        _bytes(config["system_instruction"])
        + _bytes(client.sent["contents"])
        + _bytes(json.dumps(config["response_json_schema"], sort_keys=True))
    )
    assert sent <= input_bytes(CALL["prompt"], INPUTS, SCHEMA)  # type: ignore[arg-type]


def test_the_estimate_counts_non_ascii_text_by_its_utf8_bytes() -> None:
    plain = input_bytes("p", {"a": "x"}, SCHEMA)
    accented = input_bytes("p", {"a": "é"}, SCHEMA)
    assert accented == plain + 1  # one letter, two bytes

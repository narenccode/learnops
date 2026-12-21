"""The hosted transports: one hosted model API at a time, chosen by setting (PRD B5.2; guide, 21 Dec 2026).

    MODEL_PROVIDER=hosted
    MODEL_HOSTED_VENDOR=gemini | groq | mistral | openrouter      which provider
    MODEL_NAME=<that provider's model>
    MODEL_HOSTED_API_KEY=<key>             from the environment only, never the command line

Each transport uses its provider's official SDK, imported only when that provider is chosen (OpenRouter
has an OpenAI-compatible API and documents the `openai` SDK for it). The
versioned prompt is the system instruction and the task's inputs are the user message (JSON);
temperature is 0 and the answer is asked for as JSON matching the task's output schema. The interface
still validates the answer itself and retries once (B5.2).

No fallback: a failure raises, and the provider's error names the vendor and the setting to change;
nothing is ever sent to another provider. The SDKs' own retries are turned off, so one call is one
request. Cost is not reported (None, never 0): free tiers bill nothing, and paid use is capped by the
key the guide provides (PRD A15.5).

The key lives only inside the SDK client: never in a repr(), a log record or an error.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any, Final, Literal, get_args

from . import messages
from .config import ConfigError
from .providers.hosted import HostedTransport
from .providers.transport import TransportError, TransportReply

Vendor = Literal["gemini", "groq", "mistral", "openrouter"]
VENDORS: Final[tuple[Vendor, ...]] = get_args(Vendor)
VENDOR_VARIABLE: Final = "MODEL_HOSTED_VENDOR"
KEY_VARIABLE: Final = "MODEL_HOSTED_API_KEY"
TEMPERATURE: Final = 0
SEED: Final = 42  # the same input gives the same answer where the provider allows it
MAX_OUTPUT_TOKENS: Final = 4096
# Gemini counts attempts: 1 is the first request only, never a retry.
NO_RETRY: Final = 1
# OpenRouter's OpenAI-compatible API (its documented base address; not a secret).
OPENROUTER_BASE_URL: Final = "https://openrouter.ai/api/v1"


class BadAnswerError(TransportError):
    """The provider answered, but with no answer text."""


def vendor_from_env(env: Mapping[str, str]) -> Vendor:
    """The provider named by MODEL_HOSTED_VENDOR; ConfigError when it is missing or unknown."""
    value = env.get(VENDOR_VARIABLE, "").strip().lower()
    for vendor in VENDORS:
        if value == vendor:
            return vendor
    raise ConfigError(
        messages.UNKNOWN_HOSTED_VENDOR.format(
            variable=VENDOR_VARIABLE, value=value or "unset", allowed=", ".join(VENDORS)
        )
    )


def _key_from_env(env: Mapping[str, str]) -> str:
    key = env.get(KEY_VARIABLE, "").strip()
    if not key:
        raise ConfigError(messages.MISSING_SETTING.format(variable=KEY_VARIABLE))
    return key


def _system(prompt: str, output_schema: Mapping[str, Any]) -> str:
    # The schema goes into the instruction too: a JSON mode alone does not say which JSON.
    schema = json.dumps(dict(output_schema), ensure_ascii=False, sort_keys=True)
    return f"{prompt}\n\nAnswer with one JSON object that matches this JSON Schema:\n{schema}"


def _user(inputs: Mapping[str, Any]) -> str:
    return json.dumps(dict(inputs), ensure_ascii=False, sort_keys=True)


def _count(value: Any) -> int | None:
    """A token count, or None when the provider did not report one: never 0 (decision record 0001 #1)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BadAnswerError("no answer text")
    return value


class _ChatCompletionsTransport:
    """An OpenAI-style chat completions API: `client.chat.completions.create(...)`."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def _request_options(self) -> dict[str, Any]:
        return {}

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"  # never the client, which holds the key

    def complete(
        self,
        *,
        model: str,
        prompt: str,
        inputs: Mapping[str, Any],
        output_schema: Mapping[str, Any],
        timeout_s: float,
    ) -> TransportReply:
        answer = self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _system(prompt, output_schema)},
                {"role": "user", "content": _user(inputs)},
            ],
            temperature=TEMPERATURE,
            seed=SEED,
            max_tokens=MAX_OUTPUT_TOKENS,
            response_format={"type": "json_object"},
            stream=False,
            timeout=timeout_s,
            **self._request_options(),
        )
        choices = getattr(answer, "choices", None) or [None]
        message = getattr(choices[0], "message", None)
        usage = getattr(answer, "usage", None)
        return TransportReply(
            text=_text(getattr(message, "content", None)),
            input_tokens=_count(getattr(usage, "prompt_tokens", None)),
            output_tokens=_count(getattr(usage, "completion_tokens", None)),
        )


class GroqTransport(_ChatCompletionsTransport):
    """Groq through its official SDK, `groq` (Apache-2.0)."""

    vendor: Final = "groq"


class OpenRouterTransport(_ChatCompletionsTransport):
    """OpenRouter through the `openai` SDK, with provider fallback disabled."""

    vendor: Final = "openrouter"

    def _request_options(self) -> dict[str, Any]:
        # OpenRouter-specific request fields go through the OpenAI SDK's extra_body.
        # Without this, OpenRouter may retry a failed provider through another provider.
        return {"extra_body": {"provider": {"allow_fallbacks": False}}}


class MistralTransport:
    """Mistral through its official SDK, `mistralai` (Apache-2.0)."""

    vendor: Final = "mistral"

    def __init__(self, client: Any, no_retry: Any = None) -> None:
        self._client = client
        self._no_retry = (
            no_retry  # tests pass a stand-in; else the SDK's RetryConfig("none")
        )

    def __repr__(self) -> str:
        return "MistralTransport()"

    def _retries(self) -> Any:
        if self._no_retry is not None:
            return self._no_retry
        from mistralai.client.utils import RetryConfig  # only when Mistral is chosen

        return RetryConfig("none", None, False)  # type: ignore[arg-type]

    def complete(
        self,
        *,
        model: str,
        prompt: str,
        inputs: Mapping[str, Any],
        output_schema: Mapping[str, Any],
        timeout_s: float,
    ) -> TransportReply:
        answer = self._client.chat.complete(
            model=model,
            messages=[
                {"role": "system", "content": _system(prompt, output_schema)},
                {"role": "user", "content": _user(inputs)},
            ],
            temperature=TEMPERATURE,
            random_seed=SEED,
            max_tokens=MAX_OUTPUT_TOKENS,
            response_format={"type": "json_object"},
            stream=False,
            retries=self._retries(),  # one call is one request
            timeout_ms=max(1, int(timeout_s * 1000)),
        )
        choices = getattr(answer, "choices", None) or [None]
        message = getattr(choices[0], "message", None)
        usage = getattr(answer, "usage", None)
        return TransportReply(
            text=_text(getattr(message, "content", None)),
            input_tokens=_count(getattr(usage, "prompt_tokens", None)),
            output_tokens=_count(getattr(usage, "completion_tokens", None)),
        )


class GeminiTransport:
    """Google Gemini through its official SDK, `google-genai` (Apache-2.0)."""

    vendor: Final = "gemini"

    def __init__(
        self, client: Any, config_type: Callable[..., Any] | None = None
    ) -> None:
        self._client = client
        self._config_type = config_type

    def __repr__(self) -> str:
        return "GeminiTransport()"

    def _config(self, **fields: Any) -> Any:
        if self._config_type is not None:
            return self._config_type(**fields)
        from google.genai import types  # only when Gemini is the chosen provider

        http = dict(fields["http_options"])
        http["retry_options"] = types.HttpRetryOptions(**http["retry_options"])
        fields["http_options"] = types.HttpOptions(**http)
        return types.GenerateContentConfig(**fields)

    def complete(
        self,
        *,
        model: str,
        prompt: str,
        inputs: Mapping[str, Any],
        output_schema: Mapping[str, Any],
        timeout_s: float,
    ) -> TransportReply:
        config = self._config(
            system_instruction=_system(prompt, output_schema),
            temperature=TEMPERATURE,
            seed=SEED,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            response_mime_type="application/json",
            response_json_schema=dict(output_schema),
            # Milliseconds. One attempt: the SDK would otherwise retry up to five times, and the
            # interface's own retry would multiply that (one transport call = one request).
            http_options={
                "timeout": max(1, int(timeout_s * 1000)),
                "retry_options": {"attempts": NO_RETRY},
            },
        )
        answer = self._client.models.generate_content(
            model=model, contents=_user(inputs), config=config
        )
        usage = getattr(answer, "usage_metadata", None)
        return TransportReply(
            text=_text(getattr(answer, "text", None)),
            input_tokens=_count(getattr(usage, "prompt_token_count", None)),
            output_tokens=_count(getattr(usage, "candidates_token_count", None)),
        )


def _groq_client(key: str) -> Any:
    import groq  # only when Groq is the chosen provider

    return groq.Groq(api_key=key, max_retries=0)


def _gemini_client(key: str) -> Any:
    from google import genai  # only when Gemini is the chosen provider
    from google.genai import types

    # Retries off for the whole client too, so no call it makes is ever repeated by the SDK.
    retry = types.HttpRetryOptions(attempts=NO_RETRY)
    return genai.Client(
        api_key=key, http_options=types.HttpOptions(retry_options=retry)
    )


def _mistral_client(key: str) -> Any:
    from mistralai.client import Mistral  # only when Mistral is the chosen provider
    from mistralai.client.utils import RetryConfig

    return Mistral(api_key=key, retry_config=RetryConfig("none", None, False))  # type: ignore[arg-type]


def _openrouter_client(key: str) -> Any:
    import openai  # only when OpenRouter is the chosen provider

    return openai.OpenAI(api_key=key, base_url=OPENROUTER_BASE_URL, max_retries=0)


def hosted_transport_from_env(env: Mapping[str, str]) -> tuple[Vendor, HostedTransport]:
    """The transport of the provider MODEL_HOSTED_VENDOR names, with the key from the environment.

    Refuses to build one without a known vendor or a key, so a service with a wrong setting does not
    start. Only the chosen provider's SDK is imported.
    """
    vendor = vendor_from_env(env)
    key = _key_from_env(env)
    if vendor == "groq":
        return vendor, GroqTransport(_groq_client(key))
    if vendor == "mistral":
        return vendor, MistralTransport(_mistral_client(key))
    if vendor == "openrouter":
        return vendor, OpenRouterTransport(_openrouter_client(key))
    return vendor, GeminiTransport(_gemini_client(key))

"""Hosted provider: one hosted model API at a time (PRD B5.2), behind an injectable transport.

Which of the supported providers is used is a setting (PRD B5.2, guide 21 Dec 2026):
hosted_transports.py builds the chosen provider's transport, which does the request through that
provider's official SDK; tests inject a fake transport. The transport takes no URL, because how a
hosted API is addressed depends on that SDK.

This class holds no API key and does not require one, so mock transports need no credential. The
real transports take the key from the environment only (PRD B5.2) and refuse to start without it.
When the provider is named (`vendor`), its failure message names it and the setting to change.

Cost is what the transport reports; else the token counts times the prices per million tokens from
MODEL_PRICE_INPUT_USD_PER_M and MODEL_PRICE_OUTPUT_USD_PER_M (an estimate, the bill is the provider's);
if neither is known, cost is None and never 0 (decision record 0001 #1). run() refuses a hosted call
with no cost, because the spend cap cannot be guarded on it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Protocol

from .. import messages
from ..config import MAX_OUTPUT_TOKENS, Prices, Provider
from .base import ProviderRequest
from .transport import DEFAULT_TIMEOUT_S, TransportProvider, TransportReply


class HostedTransport(Protocol):
    def complete(
        self,
        *,
        model: str,
        prompt: str,
        inputs: Mapping[str, Any],
        output_schema: Mapping[str, Any],
        timeout_s: float,
    ) -> TransportReply: ...


class HostedProvider(TransportProvider):
    unreachable_message = messages.HOSTED_UNREACHABLE

    def __init__(
        self,
        *,
        model: str,
        transport: HostedTransport,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        vendor: str = "",
        prices: Prices | None = None,
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
    ) -> None:
        super().__init__(model=model, timeout_s=timeout_s)
        self._wire = transport
        self._vendor = vendor
        self._prices = prices
        self._max_output = max_output_tokens

    @property
    def name(self) -> Provider:
        return "hosted"

    def _unreachable_message(self) -> str:
        if self._vendor:
            return messages.HOSTED_VENDOR_UNREACHABLE.format(vendor=self._vendor)
        return self.unreachable_message

    def _deliver(self, request: ProviderRequest) -> TransportReply:
        return self._wire.complete(
            model=self._model,
            prompt=request.prompt,
            inputs=request.inputs,
            output_schema=request.output_schema,
            timeout_s=self._timeout_s,
        )

    def max_cost_usd(self, request: ProviderRequest) -> float | None:
        """The most one call can cost, before it is sent (the spend guard, design §4.2), or None with no prices.

        Input: the request's UTF-8 bytes, since a token is never shorter than one byte, so the real count
        is lower (a safe overestimate). Output: the most the transport lets the model write."""
        if self._prices is None:
            return None
        text = json.dumps(
            [request.prompt, request.output_schema, request.inputs],
            ensure_ascii=False,
            sort_keys=True,
        )
        return self._prices.cost(len(text.encode("utf-8")), self._max_output)

    def _cost(self, reply: TransportReply) -> float | None:
        """The cost the transport reports; else tokens times the configured prices; else None."""
        if reply.cost_estimate is not None:
            return reply.cost_estimate
        if (
            self._prices is not None
            and reply.input_tokens is not None
            and reply.output_tokens is not None
        ):
            return self._prices.cost(reply.input_tokens, reply.output_tokens)
        return None

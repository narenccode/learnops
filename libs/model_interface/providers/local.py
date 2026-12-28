"""Local provider: the lab model endpoint (PRD B5.2), behind an injectable transport.

A LocalTransport does the actual request. The real one is `model_interface.model_transport`
(OpenAI-compatible chat completions on the lab llama-server, decision 0032); create_provider() uses it
unless a test passes its own. LocalProvider and run() do not depend on the wire protocol.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, Protocol

from .. import messages
from ..config import ConfigError, Provider
from .base import ProviderRequest
from .transport import DEFAULT_TIMEOUT_S, TransportProvider, TransportReply

# A local model has no billed cost (decision record 0001 #2).
LOCAL_COST_USD: Final = 0.0


class LocalTransport(Protocol):
    def complete(
        self,
        *,
        url: str,
        model: str,
        prompt: str,
        inputs: Mapping[str, Any],
        output_schema: Mapping[str, Any],
        timeout_s: float,
    ) -> TransportReply: ...


class LocalProvider(TransportProvider):
    unreachable_message = messages.LOCAL_UNREACHABLE

    def __init__(
        self,
        *,
        url: str,
        model: str,
        transport: LocalTransport,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        if not url.strip():
            raise ConfigError(
                messages.MISSING_SETTING.format(variable="MODEL_LOCAL_URL")
            )
        super().__init__(model=model, timeout_s=timeout_s)
        self._url = url
        self._wire = transport

    @property
    def name(self) -> Provider:
        return "local"

    def _deliver(self, request: ProviderRequest) -> TransportReply:
        return self._wire.complete(
            url=self._url,
            model=self._model,
            prompt=request.prompt,
            inputs=request.inputs,
            output_schema=request.output_schema,
            timeout_s=self._timeout_s,
        )

    def _cost(self, reply: TransportReply) -> float | None:
        return LOCAL_COST_USD

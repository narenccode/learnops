"""What the local and hosted providers share (PRD B5.2).

Both reach a model through an injected transport. TransportProvider.complete() is the one place
that calls a transport and handles its failure, so the two providers cannot drift apart. A subclass
supplies only what differs: how it calls its transport, its cost, and its "unreachable" message.

A provider never holds a credential, so one cannot appear in a provider's repr(), in a log record
or in an error. Credentials belong to the real transport, which does not exist yet (design Q19).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar, Final

from .. import messages
from ..config import DEFAULT_MODEL_TIMEOUT_S, ConfigError, Provider
from ..errors import ProviderUnavailable
from .base import ProviderRequest, ProviderResponse

DEFAULT_TIMEOUT_S: Final = (
    DEFAULT_MODEL_TIMEOUT_S  # MODEL_TIMEOUT_S overrides it (config.py)
)


@dataclass(frozen=True)
class TransportReply:
    text: str = field(repr=False)  # repr() must never carry model output (PRD B5.3)
    input_tokens: int | None = None  # None: the endpoint did not report usage
    output_tokens: int | None = None
    # US dollars. None: not reported, and never assumed to be 0.
    cost_estimate: float | None = None


class TransportError(Exception):
    """The transport could not get an answer (unreachable, timeout, bad status)."""


class TransportProvider(ABC):
    unreachable_message: ClassVar[str]

    def __init__(self, *, model: str, timeout_s: float = DEFAULT_TIMEOUT_S) -> None:
        if not model.strip():
            raise ConfigError(messages.MISSING_SETTING.format(variable="MODEL_NAME"))
        self._model = model
        self._timeout_s = timeout_s

    @property
    @abstractmethod
    def name(self) -> Provider: ...

    @property
    def model(self) -> str:
        return self._model

    def _unreachable_message(self) -> str:
        """The failure message, with a {detail} slot for the error's class name."""
        return self.unreachable_message

    @abstractmethod
    def _deliver(self, request: ProviderRequest) -> TransportReply:
        """Call this provider's transport."""

    @abstractmethod
    def _cost(self, reply: TransportReply) -> float | None:
        """This provider's cost for one reply, in US dollars; None when not known."""

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        try:
            reply = self._deliver(request)
            return ProviderResponse(
                text=reply.text,
                input_tokens=reply.input_tokens,
                output_tokens=reply.output_tokens,
                cost_estimate=self._cost(reply),
            )
        except Exception as error:
            # Any failure, also a reply that is not a TransportReply. Only the exception's class
            # name is kept: its message and the chained original could hold a URL, the request or
            # learner content, so the chain is cut (from None).
            raise ProviderUnavailable(
                self._unreachable_message().format(detail=type(error).__name__)
            ) from None

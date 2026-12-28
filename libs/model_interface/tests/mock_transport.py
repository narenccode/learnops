"""The one test double for a local or hosted transport. It never touches a network."""

from __future__ import annotations

from typing import Any

from model_interface.config import Prices
from model_interface.providers import TransportReply

# For tests that run a hosted provider through run(): a hosted call with no cost is refused.
TEST_PRICES = Prices(input_usd_per_m=0.1, output_usd_per_m=0.2)


class MockTransport:
    """Answers with a fixed reply or raises a fixed error, and records every call.

    The keyword-only complete() fits both LocalTransport and HostedTransport. A test can assert on
    calls to prove a transport was used, or was never used.
    """

    def __init__(
        self,
        reply: Any = None,
        error: Exception | None = None,
    ) -> None:
        self.reply = (
            reply
            if reply is not None
            else TransportReply('{"echo": "ok"}', input_tokens=10, output_tokens=5)
        )
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def complete(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.reply

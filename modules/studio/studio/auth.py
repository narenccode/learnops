"""The LTI session of the gateway, read for every Studio request (PRD SEC-02, FR-S-10).

The client is shared with the other tools behind the gateway and lives in `libs/gateway_session`.
This module binds it to Studio's tool name and Studio's messages (design section 9, SEC-01).
"""

from gateway_session import (
    ROLES,
    SESSION_COOKIE,
    AccessRefused,
    Principal,
    SessionSource,
)
from gateway_session import GatewaySessions as _GatewaySessions

from studio import messages

__all__ = [
    "ROLES",
    "SESSION_COOKIE",
    "TOOL",
    "AccessRefused",
    "GatewaySessions",
    "Principal",
    "SessionSource",
]

TOOL = "studio"
_MESSAGES = {
    "session_ended": messages.SESSION_ENDED,
    "session_wrong_tool": messages.WRONG_TOOL,
    "not_allowed": messages.NOT_ALLOWED,
    "gateway_not_set_up": messages.GATEWAY_NOT_SET_UP,
    "gateway_unavailable": messages.GATEWAY_DOWN,
    "gateway_bad_answer": messages.GATEWAY_BAD_ANSWER,
}


class GatewaySessions(_GatewaySessions):
    """The shared client, asking for Studio sessions."""

    def __init__(self, base_url: str, *, timeout_seconds: float) -> None:
        super().__init__(
            base_url, tool=TOOL, messages=_MESSAGES, timeout_seconds=timeout_seconds
        )

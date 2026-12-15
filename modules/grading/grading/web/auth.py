"""Who is asking: the LTI gateway's session, read with the shared client (PRD SEC-01, SEC-02).

Grading does no LTI itself. `libs/gateway_session` asks the gateway about the session cookie for
the tool `grading` and checks the answer again: a mentor or an administrator; a learner is refused
(EXT-07). This module binds the client to grading's tool name and grading's own sentences.
"""

from __future__ import annotations

from typing import Final

from gateway_session import MESSAGE_CODES
from gateway_session import GatewaySessions as _GatewaySessions

from .. import messages

TOOL: Final = "grading"


class GatewaySessions(_GatewaySessions):
    """The shared client, asking for grading sessions."""

    def __init__(self, base_url: str, *, timeout_seconds: float) -> None:
        sentences = {code: messages.ERRORS[code][0] for code in MESSAGE_CODES}
        super().__init__(
            base_url, tool=TOOL, messages=sentences, timeout_seconds=timeout_seconds
        )

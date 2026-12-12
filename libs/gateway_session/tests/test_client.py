"""The shared session client's own promises; its behaviour against a gateway is covered by
`modules/studio/tests/test_studio_session.py`."""

from __future__ import annotations

import pytest
from gateway_session import MESSAGE_CODES, AccessRefused, GatewaySessions

MESSAGES = {code: f"text for {code}" for code in MESSAGE_CODES}


def test_a_tool_without_every_sentence_fails_at_start_up() -> None:
    with pytest.raises(KeyError):
        GatewaySessions(
            "http://127.0.0.1:1", tool="checker", messages={}, timeout_seconds=1
        )


def test_the_refusal_uses_the_tool_s_own_sentence() -> None:
    client = GatewaySessions(
        "http://127.0.0.1:1", tool="checker", messages=MESSAGES, timeout_seconds=1
    )
    with pytest.raises(AccessRefused) as refused:
        client.session("not a cookie value")
    assert refused.value.status == 401
    assert refused.value.message == "text for session_ended"

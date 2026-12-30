"""The placement's id is passed on when the gateway sends one (player design 3.7)."""

import json
from typing import Any

import pytest

from gateway_session import MESSAGE_CODES, GatewaySessions


def answer(resource_link: Any) -> bytes:
    launch: dict[str, Any] = {
        "iss": "https://moodle.invalid",
        "sub": "7",
        "role": "mentor",
        "context": {"id": "42"},
    }
    if resource_link is not None:
        launch["resource_link"] = resource_link
    return json.dumps({"tool": "video", "launch": launch}).encode()


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ({"id": "link-1"}, "link-1"),
        (None, None),  # an older answer is still accepted
        ({"id": 5}, None),
        ({"id": ""}, None),
        ("junk", None),
    ],
)
def test_the_resource_link_id_is_optional(sent: Any, expected: str | None) -> None:
    sessions = GatewaySessions(
        "https://gateway.invalid",
        tool="video",
        messages={code: code for code in MESSAGE_CODES},
        timeout_seconds=1,
    )
    assert sessions._principal(answer(sent)).resource_link_id == expected

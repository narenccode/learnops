"""The client against the real `libs/lti` gateway app, served over HTTP on this machine.

Only the session is made by hand (no Moodle launch); the gateway code that answers `/lti/session` is
the real one, so a change to its answer fails here. All data is the contract's test example.
"""

import json
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import uvicorn

from lti.gateway.app import create_app
from lti.gateway.config import config_from_env
from lti.gateway.csrf import csrf_token
from lti.gateway.routing import Tool
from lti.gateway.sessions import InMemorySessionStore
from lti.gateway.verifier import LaunchResult
from gateway_session import (
    MESSAGE_CODES,
    AccessRefused,
    GatewaySessions,
    Principal,
)

EXAMPLES = (
    Path(__file__).resolve().parents[3] / "contracts" / "examples" / "lti-launch.v1"
)
ENV = {
    "GATEWAY_BASE_URL": "https://gateway.test",
    "LTI_ISSUER": "https://moodle45.test",
    "LTI_CLIENT_ID": "test-client",
    "LTI_DEPLOYMENT_ID": "1",
    "LTI_AUTH_LOGIN_URL": "https://moodle45.test/mod/lti/auth.php",
    "LTI_ACCESS_TOKEN_URL": "https://moodle45.test/mod/lti/token.php",
    "LTI_PLATFORM_JWKS_URL": "https://moodle45.test/mod/lti/certs.php",
    "VIDEO_APP_URL": "https://gateway.test/video/",
    "GRADING_APP_URL": "https://gateway.test/grading/",
    "LTI_GATEWAY_ALLOW_MEMORY_STORE_LAB_ONLY": "true",
}


@dataclass
class Running:
    url: str
    store: InMemorySessionStore
    launch: LaunchResult


@pytest.fixture
def gateway() -> Iterator[Running]:
    example = json.loads(
        (EXAMPLES / "instructor-mentor.json").read_text(encoding="utf-8")
    )
    store = InMemorySessionStore()
    app = create_app(config_from_env(ENV), store=store)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, log_level="critical")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert (
            thread.is_alive() and time.monotonic() < deadline
        ), "the gateway did not start"
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield Running(
            f"http://127.0.0.1:{port}", store, LaunchResult.model_validate(example)
        )
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def ask(gateway: Running, cookie: str, tool: str = "video") -> Principal:
    messages = {code: code for code in MESSAGE_CODES}
    client = GatewaySessions(
        gateway.url, tool=tool, messages=messages, timeout_seconds=5
    )
    return client.session(cookie)


def test_a_real_session_answer_becomes_the_principal(gateway: Running) -> None:
    cookie = gateway.store.create(gateway.launch, Tool.VIDEO)
    launch = gateway.launch
    assert ask(gateway, cookie) == Principal(
        launch.iss,
        launch.sub,
        launch.role,
        launch.context.id,
        launch.context.title,
        csrf_token=csrf_token(
            cookie
        ),  # the gateway derives it from the cookie (SEC-09)
        resource_link_id=launch.resource_link.id,
    )


@pytest.mark.parametrize(
    ("session_tool", "asked", "cookie", "refusal"),
    [
        (Tool.GRADING, "video", None, (403, "session_wrong_tool")),
        (Tool.VIDEO, "video", "not-a-session", (401, "session_ended")),
        (Tool.VIDEO, "nothing", None, (503, "gateway_not_set_up")),
    ],
)
def test_the_real_refusals_are_understood(
    gateway: Running,
    session_tool: Tool,
    asked: str,
    cookie: str | None,
    refusal: tuple[int, str],
) -> None:
    made = gateway.store.create(gateway.launch, session_tool)
    with pytest.raises(AccessRefused) as seen:
        ask(gateway, cookie or made, asked)
    assert (seen.value.status, seen.value.code) == refusal

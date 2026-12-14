"""The shared client against an imitation gateway, asking as the checker (SEC-02, EXT-07)."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from gateway_session import (
    MESSAGE_CODES,
    SESSION_COOKIE,
    AccessRefused,
    GatewaySessions,
    Principal,
)

COOKIE = "made-up-session-value"
MESSAGES = {code: f"text for {code}" for code in MESSAGE_CODES}


def answer(**changes: Any) -> dict[str, Any]:
    launch: dict[str, Any] = {
        "iss": "https://moodle.example.test",
        "sub": "user-7",
        "role": "mentor",
        "context": {"id": "42", "title": "Demo course"},
    }
    body: dict[str, Any] = {"tool": "checker", "launch": launch}
    for key, value in changes.items():
        (launch if key in launch else body)[key] = value
    return body


class Gateway:
    def __init__(self) -> None:
        self.status = 200
        self.raw = json.dumps(answer()).encode()
        self.location = ""
        self.delay = 0.0
        self.asked: list[tuple[str, str | None]] = []
        self.url = ""


@pytest.fixture
def gateway() -> Iterator[Gateway]:
    fake = Gateway()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the name http.server looks for
            fake.asked.append((self.path, self.headers.get("Cookie")))
            if fake.delay:
                threading.Event().wait(fake.delay)
            self.send_response(302 if fake.location else fake.status)
            if fake.location:
                self.send_header("Location", fake.location)
            self.send_header("Content-Length", str(len(fake.raw)))
            self.end_headers()
            self.wfile.write(fake.raw)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()


def ask(url: str, tool: str = "checker", timeout: float = 2.0) -> Principal:
    client = GatewaySessions(url, tool=tool, messages=MESSAGES, timeout_seconds=timeout)
    return client.session(COOKIE)


def refusal(url: str, timeout: float = 2.0) -> tuple[int, str]:
    with pytest.raises(AccessRefused) as caught:
        ask(url, timeout=timeout)
    assert caught.value.message == f"text for {caught.value.code}"
    return caught.value.status, caught.value.code


def test_a_session_gives_the_principal(gateway: Gateway) -> None:
    assert ask(gateway.url) == Principal(
        "https://moodle.example.test", "user-7", "mentor", "42", "Demo course"
    )
    assert gateway.asked == [
        ("/lti/session?tool=checker", f"{SESSION_COOKIE}={COOKIE}")
    ]


def test_a_tool_name_cannot_add_to_the_query(gateway: Gateway) -> None:
    with pytest.raises(AccessRefused):
        ask(gateway.url, tool="a&tool=video")
    assert [path for path, _ in gateway.asked] == ["/lti/session?tool=a%26tool%3Dvideo"]


@pytest.mark.parametrize(
    ("status", "error", "expected"),
    [
        (401, "session_ended", (401, "session_ended")),
        (403, "session_wrong_tool", (403, "session_wrong_tool")),
        (403, "something_new", (403, "not_allowed")),
        (404, "tool_unknown", (503, "gateway_not_set_up")),
        (500, "anything", (503, "gateway_unavailable")),
        (204, "anything", (503, "gateway_unavailable")),
    ],
)
def test_each_answer_of_the_gateway_is_refused_as_it_should_be(
    gateway: Gateway, status: int, error: str, expected: tuple[int, str]
) -> None:
    gateway.status, gateway.raw = status, json.dumps({"error": error}).encode()
    assert refusal(gateway.url) == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"tool": "video"},
        {"role": "teacher"},
        {"iss": ""},
        {"sub": 5},
        {"context": {"id": "042"}},
        {"context": "42"},
    ],
)
def test_an_answer_that_is_not_a_b3_result_for_this_tool_is_refused(
    gateway: Gateway, changes: dict[str, Any]
) -> None:
    gateway.raw = json.dumps(answer(**changes)).encode()
    assert refusal(gateway.url) == (503, "gateway_bad_answer")


def test_a_learner_is_refused_even_if_the_gateway_let_one_through(
    gateway: Gateway,
) -> None:
    gateway.raw = json.dumps(answer(role="learner")).encode()
    assert refusal(gateway.url) == (403, "not_allowed")


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"[" * 30_000 + b"]" * 30_000,
        b" " * (64 * 1024) + json.dumps(answer()).encode(),
        # What is read still parses, so only the size check can refuse this one.
        json.dumps(answer()).encode() + b" " * (64 * 1024),
    ],
    ids=["not json", "deeply nested", "too long", "padded after"],
)
def test_an_answer_that_cannot_be_read_safely_is_refused(
    gateway: Gateway, raw: bytes
) -> None:
    gateway.raw = raw
    assert refusal(gateway.url) == (503, "gateway_bad_answer")


def test_a_redirect_is_not_followed(gateway: Gateway) -> None:
    gateway.location = f"{gateway.url}/elsewhere"
    assert refusal(gateway.url) == (503, "gateway_unavailable")
    assert len(gateway.asked) == 1


def test_a_slow_gateway_is_a_503(gateway: Gateway) -> None:
    gateway.delay = 1.0
    assert refusal(gateway.url, timeout=0.2) == (503, "gateway_unavailable")


def test_the_cookie_never_goes_to_a_proxy_named_in_the_environment(
    gateway: Gateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    unused = socket.socket()
    unused.bind(("127.0.0.1", 0))  # bound and not listening: a request to it fails
    try:
        for name in ("http_proxy", "HTTP_PROXY"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{unused.getsockname()[1]}")
        for name in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
        assert ask(gateway.url).sub == "user-7"
    finally:
        unused.close()


@pytest.mark.parametrize(("sent", "kept"), [("t0ken", "t0ken"), (None, ""), (5, "")])
def test_the_csrf_token_is_kept_only_when_it_is_text(
    gateway: Gateway, sent: Any, kept: str
) -> None:
    body = answer() if sent is None else {**answer(), "csrf_token": sent}
    gateway.raw = json.dumps(body).encode()
    assert ask(gateway.url).csrf_token == kept

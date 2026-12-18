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


HEX = "0123456789abcdef"
GOOD = HEX * 4  # the shape the gateway sends: 64 lowercase hexadecimal digits


def test_the_csrf_token_of_the_answer_reaches_the_principal(gateway: Gateway) -> None:
    gateway.raw = json.dumps(answer(csrf_token=GOOD)).encode()
    principal = ask(gateway.url)
    assert principal.csrf_token == GOOD
    assert principal == Principal(
        "https://moodle.example.test", "user-7", "mentor", "42", "Demo course", GOOD
    )


def test_the_csrf_token_is_not_in_the_printed_form_of_the_principal(
    gateway: Gateway,
) -> None:
    # The token is a secret for as long as the session lives (an HMAC keyed by the cookie). A log
    # line, an exception or a failing test's output that prints the principal must not carry it.
    gateway.raw = json.dumps(answer(csrf_token=GOOD)).encode()
    principal = ask(gateway.url)
    assert GOOD not in repr(principal) and GOOD not in str(principal)
    assert principal.csrf_token == GOOD  # still readable by the route that checks it
    other = Principal(
        principal.iss, principal.sub, principal.role, principal.context_id,
        principal.context_title, HEX[::-1] * 4,
    )  # fmt: skip
    assert principal != other  # equality still compares the token


def test_an_answer_without_a_csrf_token_gives_none(gateway: Gateway) -> None:
    # An older gateway sends none. The Principal says so; it never invents a value.
    assert ask(gateway.url).csrf_token is None


@pytest.mark.parametrize(
    "value",
    [
        "",
        "abc",
        GOOD[:-1],
        GOOD + "0",
        GOOD.upper(),
        "g" * 64,
        f" {GOOD[:-1]}",
        f"{GOOD}\n",
        f"{GOOD[:32]}\n{GOOD[33:]}",
        "٠"
        * 64,  # Arabic-Indic digits: digits for \d, but not hexadecimal digits for us
        "a" * 100_000,
        None,
        7,
        True,
        [GOOD],
        {"value": GOOD},
    ],
    ids=lambda value: repr(value)[:24],
)
def test_a_csrf_token_that_is_not_a_token_is_refused(
    gateway: Gateway, value: Any
) -> None:
    gateway.raw = json.dumps(answer(csrf_token=value)).encode()
    assert refusal(gateway.url) == (503, "gateway_bad_answer")


def test_the_gateway_s_own_token_has_the_shape_the_client_accepts(
    gateway: Gateway,
) -> None:
    # If the gateway ever changes how it writes the token, this fails here and not in a route.
    from lti.gateway.csrf import csrf_token

    made = csrf_token("a-session-value")
    gateway.raw = json.dumps(answer(csrf_token=made)).encode()
    assert ask(gateway.url).csrf_token == made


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

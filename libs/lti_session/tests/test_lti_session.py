"""The gateway client against a small local HTTP server standing in for the gateway."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from lti_session import AccessRefused, GatewaySessions, Principal

LAUNCH = {
    "iss": "https://moodle.invalid",
    "sub": "7",
    "role": "mentor",
    "context": {"id": "42"},
}


class Gateway:
    status = 200
    body: Any = {"tool": "video", "launch": LAUNCH}
    raw: bytes | None = None  # sent instead of `body`
    seen: list[tuple[str, str]] = []
    url = ""


@pytest.fixture
def gateway() -> Iterator[Gateway]:
    state = Gateway()
    state.seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            state.seen.append((self.path, self.headers.get("Cookie", "")))
            raw = (
                state.raw if state.raw is not None else json.dumps(state.body).encode()
            )
            self.send_response(state.status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args: Any) -> None:  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    yield state
    server.shutdown()
    server.server_close()


def ask(gateway: Gateway, cookie: str = "abc") -> Principal:
    return GatewaySessions(gateway.url, "video", timeout_seconds=5).session(cookie)


def refusal(gateway: Gateway, cookie: str = "abc") -> tuple[int, str]:
    with pytest.raises(AccessRefused) as error:
        ask(gateway, cookie)
    return error.value.status, error.value.code


def test_a_mentor_session_is_returned_and_only_the_cookie_is_sent(
    gateway: Gateway,
) -> None:
    assert ask(gateway) == Principal("https://moodle.invalid", "7", "mentor", "42")
    assert gateway.seen == [("/lti/session?tool=video", "__Host-learnops-session=abc")]


def test_a_cookie_that_cannot_be_ours_is_never_sent(gateway: Gateway) -> None:
    assert refusal(gateway, "a; other=1") == (401, "session_ended")
    assert gateway.seen == []


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (401, {}, (401, "session_ended")),
        (403, {"error": "session_wrong_tool"}, (403, "wrong_tool")),
        (403, {"error": "other"}, (403, "not_allowed")),
        (404, {"error": "tool_unknown"}, (503, "gateway_not_set_up")),
        (500, {}, (503, "gateway_unavailable")),
        (302, {}, (503, "gateway_unavailable")),
        (200, {"tool": "studio", "launch": LAUNCH}, (503, "gateway_bad_answer")),
        (
            200,
            {"tool": "video", "launch": {**LAUNCH, "role": "learner"}},
            (403, "not_allowed"),
        ),
        (
            200,
            {"tool": "video", "launch": {**LAUNCH, "context": {"id": "4a"}}},
            (503, "gateway_bad_answer"),
        ),
        (200, ["not an object"], (503, "gateway_bad_answer")),
    ],
)
def test_every_other_answer_is_refused(
    gateway: Gateway, status: int, body: Any, expected: tuple[int, str]
) -> None:
    gateway.status, gateway.body = status, body
    assert refusal(gateway) == expected


def test_an_unreachable_gateway_is_refused() -> None:
    with pytest.raises(AccessRefused) as error:
        GatewaySessions("http://127.0.0.1:9", "video", timeout_seconds=1).session("abc")
    assert error.value.code == "gateway_unavailable"


def test_an_unknown_role_is_refused(gateway: Gateway) -> None:
    gateway.body = {"tool": "video", "launch": {**LAUNCH, "role": "manager"}}
    assert refusal(gateway) == (503, "gateway_bad_answer")


def test_an_answer_over_the_size_limit_is_refused(gateway: Gateway) -> None:
    # Padding after the JSON: what is read still parses, so only the size check can refuse it.
    good = json.dumps({"tool": "video", "launch": LAUNCH}).encode()
    gateway.raw = good + b" " * (64 * 1024)
    assert refusal(gateway) == (503, "gateway_bad_answer")


@pytest.mark.parametrize(
    ("status", "expected"),
    [(200, (503, "gateway_bad_answer")), (403, (403, "not_allowed"))],
)
def test_a_very_deeply_nested_answer_is_refused(
    gateway: Gateway, status: int, expected: tuple[int, str]
) -> None:
    gateway.status, gateway.raw = status, b"[" * 60_000
    assert refusal(gateway) == expected


def test_the_cookie_never_goes_to_a_proxy(
    gateway: Gateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")  # nothing listens there
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    assert ask(gateway).role == "mentor"

"""FR-S-10, SEC-02, EXT-07, B3 sections 6 to 8: a Studio request is allowed only with a gateway session.

The gateway of `libs/lti/gateway` is imitated by a small local HTTP server that answers like its
`GET /lti/session`. Test data only: made-up issuer, user and course.
"""

import io
import json
import logging
import socket
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studio.auth import (
    SESSION_COOKIE,
    AccessRefused,
    GatewaySessions,
    Principal,
)
from studio import messages
from studio.config import Settings
from studio.logs import configure_logging
from studio.web import create_app

ISS = "https://moodle.example.test"
COOKIE_VALUE = "c3VwZXItc2VjcmV0LXNlc3Npb24tdG9rZW4"


def answer(**changes: Any) -> dict[str, Any]:
    launch: dict[str, Any] = {
        "iss": ISS,
        "sub": "user-7",
        "deployment_id": "1",
        "message_type": "LtiResourceLinkRequest",
        "role": "mentor",
        "context": {"id": "42", "title": "Demo course"},
        "resource_link": {"id": "rl-1"},
        "name": "Test Mentor",
        "email": "mentor@example.test",
    }
    body: dict[str, Any] = {
        "tool": "studio",
        "launch": launch,
        "idle_limit_seconds": 7200,
    }
    for key, value in changes.items():
        if key in launch:
            launch[key] = value
        else:
            body[key] = value
    return body


class FakeGateway:
    """What the imitation gateway should answer, and what it was asked."""

    def __init__(self) -> None:
        self.status = 200
        self.body: Any = answer()
        self.raw: bytes | None = None
        self.delay = 0.0
        self.redirect_to: str | None = None
        self.requests: list[tuple[str, str | None]] = []


@pytest.fixture
def gateway() -> Iterator[tuple[FakeGateway, str]]:
    fake = FakeGateway()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the name http.server looks for
            fake.requests.append((self.path, self.headers.get("Cookie")))
            if fake.delay:
                threading.Event().wait(fake.delay)
            if fake.redirect_to:
                self.send_response(302)
                self.send_header("Location", fake.redirect_to)
                self.end_headers()
                return
            payload = (
                fake.raw if fake.raw is not None else json.dumps(fake.body).encode()
            )
            self.send_response(fake.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake, f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def client_for(base_url: str, timeout: float = 2.0) -> GatewaySessions:
    return GatewaySessions(base_url, timeout_seconds=timeout)


def refusal(
    base_url: str, cookie: str = COOKIE_VALUE, timeout: float = 2.0
) -> AccessRefused:
    with pytest.raises(AccessRefused) as caught:
        client_for(base_url, timeout).session(cookie)
    assert caught.value.message
    return caught.value


# --- the client of the gateway ----------------------------------------------------------------


def test_a_valid_session_gives_the_principal(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    principal = client_for(url).session(COOKIE_VALUE)
    assert principal == Principal(
        iss=ISS,
        sub="user-7",
        role="mentor",
        context_id="42",
        context_title="Demo course",
        resource_link_id="rl-1",
    )
    assert fake.requests == [
        ("/lti/session?tool=studio", f"{SESSION_COOKIE}={COOKIE_VALUE}")
    ]


def test_a_title_may_be_absent(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    fake.body = answer(context={"id": "42"})
    assert client_for(url).session(COOKIE_VALUE).context_title is None


def test_an_administrator_is_accepted(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    fake.body = answer(role="administrator")
    assert client_for(url).session(COOKIE_VALUE).role == "administrator"


def test_an_ended_session_is_a_401(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    fake.status, fake.body = 401, {"error": "session_ended", "message": "x"}
    refused = refusal(url)
    assert (refused.status, refused.code) == (401, "session_ended")


def test_a_session_for_another_tool_is_a_403(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    fake.status, fake.body = 403, {"error": "session_wrong_tool", "message": "x"}
    refused = refusal(url)
    assert (refused.status, refused.code) == (403, "session_wrong_tool")


def test_any_other_403_is_not_allowed(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    fake.status, fake.body = 403, {"error": "something_new", "message": "x"}
    refused = refusal(url)
    assert (refused.status, refused.code) == (403, "not_allowed")


def test_a_gateway_that_does_not_know_studio_is_a_503(
    gateway: tuple[FakeGateway, str],
) -> None:
    fake, url = gateway
    fake.status, fake.body = 404, {"error": "tool_unknown", "message": "x"}
    refused = refusal(url)
    assert (refused.status, refused.code) == (503, "gateway_not_set_up")


@pytest.mark.parametrize(
    ("status", "error", "sentence"),
    [
        (401, None, messages.SESSION_ENDED),
        (403, "session_wrong_tool", messages.WRONG_TOOL),
        (403, None, messages.NOT_ALLOWED),
        (404, "tool_unknown", messages.GATEWAY_NOT_SET_UP),
        (500, None, messages.GATEWAY_DOWN),
        (200, None, messages.GATEWAY_BAD_ANSWER),
    ],
)
def test_each_refusal_shows_studio_s_own_sentence(
    gateway: tuple[FakeGateway, str], status: int, error: str | None, sentence: str
) -> None:
    fake, url = gateway
    fake.status, fake.body = status, {"error": error}
    assert refusal(url).message == sentence


@pytest.mark.parametrize("status", [500, 502, 503, 302, 204])
def test_a_gateway_that_fails_is_a_503(
    gateway: tuple[FakeGateway, str], status: int
) -> None:
    fake, url = gateway
    fake.status, fake.body = status, {}
    refused = refusal(url)
    assert (refused.status, refused.code) == (503, "gateway_unavailable")


def test_a_redirect_is_not_followed(gateway: tuple[FakeGateway, str]) -> None:
    fake, url = gateway
    fake.redirect_to = f"{url}/elsewhere"
    refused = refusal(url)
    assert refused.status == 503
    assert [path for path, _ in fake.requests] == ["/lti/session?tool=studio"]


def test_a_gateway_that_does_not_answer_in_time_is_a_503(
    gateway: tuple[FakeGateway, str],
) -> None:
    fake, url = gateway
    fake.delay = 1.0
    refused = refusal(url, timeout=0.2)
    assert (refused.status, refused.code) == (503, "gateway_unavailable")


def test_nothing_listening_is_a_503() -> None:
    refused = refusal("http://127.0.0.1:9", timeout=0.5)
    assert (refused.status, refused.code) == (503, "gateway_unavailable")


def test_the_cookie_never_goes_to_a_proxy_named_in_the_environment(
    gateway: tuple[FakeGateway, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Studio asks the gateway directly. A proxy variable of the host must not see the session cookie.
    fake, url = gateway
    seen: list[str | None] = []

    class Proxy(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the name http.server looks for
            seen.append(self.headers.get("Cookie"))
            self.send_response(502)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    try:
        for name in ("http_proxy", "HTTP_PROXY"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{proxy.server_address[1]}")
        for name in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
        principal = client_for(url).session(COOKIE_VALUE)
    finally:
        proxy.shutdown()
        proxy.server_close()
    assert seen == []
    assert principal.sub == "user-7"
    assert fake.requests[0][1] == f"{SESSION_COOKIE}={COOKIE_VALUE}"


@pytest.mark.parametrize(
    "reply",
    [
        b"this is not http\r\n\r\n",
        b"HTTP/1.1 abc nonsense\r\n\r\n",
        b"",  # the connection is closed without a word
        b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{",  # cut short
    ],
)
def test_a_reply_that_is_not_http_is_a_503(reply: bytes) -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)

    def serve() -> None:
        connection, _ = listener.accept()
        with connection:
            connection.recv(4096)
            connection.sendall(reply)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        refused = refusal(f"http://127.0.0.1:{listener.getsockname()[1]}", timeout=2.0)
    finally:
        listener.close()
        thread.join(timeout=2)
    # A cut-short body may arrive as half an answer: still a 503, never an unhandled error.
    assert refused.status == 503
    assert refused.code in ("gateway_unavailable", "gateway_bad_answer")


@pytest.mark.parametrize("status", [200, 403, 500])
def test_a_deeply_nested_answer_is_a_503_not_a_crash(
    gateway: tuple[FakeGateway, str], status: int
) -> None:
    fake, url = gateway
    fake.status = status
    fake.raw = b"[" * 30_000 + b"]" * 30_000
    refused = refusal(url)
    assert refused.status in (403, 503)


@pytest.mark.parametrize(
    "raw",
    [b"not json", b"[]", b'"text"', b"{}", b'{"launch": 3, "tool": "studio"}'],
)
def test_an_answer_that_is_not_the_expected_shape_is_a_503(
    gateway: tuple[FakeGateway, str], raw: bytes
) -> None:
    fake, url = gateway
    fake.raw = raw
    refused = refusal(url)
    assert (refused.status, refused.code) == (503, "gateway_bad_answer")


@pytest.mark.parametrize(
    "changes",
    [
        {"tool": "video"},
        {"tool": None},
        {"role": "learner"},
        {"role": "teacher"},
        {"iss": ""},
        {"iss": 5},
        {"sub": ""},
        {"context": {"id": "042"}},
        {"context": {"id": "0"}},
        {"context": {"id": "4 2"}},
        {"context": {"id": "٤٢"}},  # Arabic-Indic digits are not ASCII digits
        {"context": {}},
        {"context": "42"},
        {"context": {"id": "42", "title": 7}},
    ],
)
def test_a_session_that_is_not_a_b3_result_for_studio_is_refused(
    gateway: tuple[FakeGateway, str], changes: dict[str, Any]
) -> None:
    fake, url = gateway
    fake.body = answer(**changes)
    refused = refusal(url)
    # A learner is refused as such (EXT-07); anything else the gateway should never send.
    assert (refused.status, refused.code) == (
        (403, "not_allowed")
        if changes.get("role") == "learner"
        else (503, "gateway_bad_answer")
    )


@pytest.mark.parametrize("cookie", ["", "a b", "a;b=c", "a\r\nX: y", "a" * 600, "é"])
def test_a_cookie_value_that_cannot_be_ours_is_not_sent(
    gateway: tuple[FakeGateway, str], cookie: str
) -> None:
    fake, url = gateway
    refused = refusal(url, cookie=cookie)
    assert (refused.status, refused.code) == (401, "session_ended")
    assert fake.requests == []


# --- the web service ----------------------------------------------------------------------------


class FakeSessions:
    def __init__(self, result: Principal | AccessRefused) -> None:
        self.result = result
        self.cookies: list[str] = []

    def session(self, cookie: str) -> Principal:
        self.cookies.append(cookie)
        if isinstance(self.result, AccessRefused):
            raise self.result
        return self.result


MENTOR = Principal(
    iss=ISS, sub="user-7", role="mentor", context_id="42", context_title="Demo course"
)


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


def web(sessions: FakeSessions | None, log_stream: io.StringIO) -> Callable[..., Any]:
    app = create_app(Settings.from_env({}), sessions=sessions)
    test_client = TestClient(app, raise_server_exceptions=False)

    def get(path: str, cookie: str | None = COOKIE_VALUE) -> Any:
        headers = {"Cookie": f"{SESSION_COOKIE}={cookie}"} if cookie else {}
        return test_client.get(path, headers=headers)

    return get


def test_the_session_route_shows_the_role_and_the_course(
    log_stream: io.StringIO,
) -> None:
    sessions = FakeSessions(MENTOR)
    response = web(sessions, log_stream)("/api/session")
    assert response.status_code == 200
    assert response.json() == {
        "role": "mentor",
        "course": {"id": "42", "title": "Demo course"},
    }
    assert response.headers["Cache-Control"] == "no-store"
    assert sessions.cookies == [COOKIE_VALUE]


def test_the_session_route_never_returns_the_name_email_or_cookie(
    log_stream: io.StringIO,
) -> None:
    body = web(FakeSessions(MENTOR), log_stream)("/api/session").text
    for secret in ("Test Mentor", "mentor@example.test", COOKIE_VALUE, "user-7"):
        assert secret not in body


def test_without_a_cookie_the_answer_is_401(log_stream: io.StringIO) -> None:
    sessions = FakeSessions(MENTOR)
    response = web(sessions, log_stream)("/api/session", cookie=None)
    assert response.status_code == 401
    assert response.json()["error"] == "session_ended"
    assert "Moodle" in response.json()["message"]
    assert sessions.cookies == []


def test_a_refusal_of_the_gateway_is_passed_on_with_a_message(
    log_stream: io.StringIO,
) -> None:
    refused = AccessRefused(
        403, "not_allowed", "Studio is not available to you. Use Moodle."
    )
    response = web(FakeSessions(refused), log_stream)("/api/session")
    assert response.status_code == 403
    assert response.json() == {"error": "not_allowed", "message": refused.message}


def test_without_a_gateway_the_answer_is_503(log_stream: io.StringIO) -> None:
    response = web(None, log_stream)("/api/session")
    assert response.status_code == 503
    assert response.json()["error"] == "gateway_not_configured"
    assert "STUDIO_LTI_GATEWAY_URL" in response.json()["message"]


def test_health_needs_no_session(log_stream: io.StringIO) -> None:
    assert web(None, log_stream)("/health", cookie=None).status_code == 200


def test_the_access_log_has_user_and_course_but_no_cookie_name_or_email(
    log_stream: io.StringIO,
) -> None:
    web(FakeSessions(MENTOR), log_stream)("/api/session")
    lines = [json.loads(line) for line in log_stream.getvalue().splitlines() if line]
    request = next(line for line in lines if line["event"] == "request")
    assert request["action"] == "GET /api/session"
    assert (request["user"], request["course"]) == ("user-7", "42")
    text = log_stream.getvalue()
    for secret in (COOKIE_VALUE, "mentor@example.test", "Test Mentor"):
        assert secret not in text


def test_a_refused_request_is_logged_without_a_user_or_course(
    log_stream: io.StringIO,
) -> None:
    web(FakeSessions(MENTOR), log_stream)("/api/session", cookie=None)
    lines = [json.loads(line) for line in log_stream.getvalue().splitlines() if line]
    request = next(line for line in lines if line["event"] == "request")
    assert request["status"] == 401
    assert (request["user"], request["course"]) == (None, None)

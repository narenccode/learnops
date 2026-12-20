"""The grading web service, part 1 (design §6.1, §13 row 14; PRD SEC-01, SEC-02, EXT-07, OPS-02 to
OPS-04, UI-05): settings, /health, the session of the LTI gateway, the error shape and the log.

The gateway is imitated: most tests pass a fake session source; one asks a small local HTTP server
that answers like `GET /lti/session`, to check that grading asks for its own tool. Test data only.
"""

from __future__ import annotations

import io
import json
import logging
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from gateway_session import MESSAGE_CODES, SESSION_COOKIE, AccessRefused, Principal
from lti.gateway.csrf import csrf_token
from grading import messages
from grading.web.app import create_app
from grading.web.auth import GatewaySessions
from grading.web.config import ConfigError, WebSettings
from grading.web.health import DatabaseDown
from grading.web.logs import configure_logging

ISS = "https://moodle53.lab.invalid"
MENTOR = Principal(ISS, "mentor-sub-1", "mentor", "6", "Demo course")
COOKIE = "cookie-value_1"
SETTINGS = WebSettings()


class Sessions:
    def __init__(self, result: Principal | AccessRefused) -> None:
        self.result = result
        self.cookies: list[str] = []

    def session(self, cookie: str) -> Principal:
        self.cookies.append(cookie)
        if isinstance(self.result, AccessRefused):
            raise self.result
        return self.result


class Heartbeats:
    def __init__(self, count: int | None) -> None:
        self.count = count
        self.asked: list[int] = []

    def recent_workers(self, within_s: int) -> int:
        self.asked.append(within_s)
        if self.count is None:
            raise DatabaseDown()
        return self.count


def client(cookie: str | None = None, **kwargs: Any) -> TestClient:
    web = TestClient(create_app(SETTINGS, **kwargs))
    if cookie is not None:
        web.cookies.set(SESSION_COOKIE, cookie)
    return web


# --- settings (OPS-02, C-06) --------------------------------------------------------------------


def test_the_defaults_need_no_environment() -> None:
    settings = WebSettings.from_env({})
    assert (settings.port, settings.log_level) == (8030, "INFO")
    assert settings.lti_gateway_url is None and settings.database_url is None


def test_the_environment_sets_every_value() -> None:
    settings = WebSettings.from_env(
        {
            "GRADING_WEB_PORT": "8031",
            "GRADING_LOG_LEVEL": "debug",
            "GRADING_LTI_GATEWAY_URL": "http://gateway:8000/",
            "GRADING_LTI_GATEWAY_TIMEOUT_SECONDS": "2.5",
            "GRADING_DATABASE_URL": "postgresql://grading:pw@db:5432/learnops",
            "GRADING_DATABASE_TIMEOUT_SECONDS": "3",
        }
    )
    assert settings.port == 8031 and settings.log_level == "DEBUG"
    assert settings.lti_gateway_url == "http://gateway:8000"
    assert settings.lti_gateway_timeout_seconds == 2.5
    assert settings.database_timeout_seconds == 3.0
    assert "pw" not in repr(settings)  # the database address can hold a password


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GRADING_WEB_PORT", "0"),
        ("GRADING_WEB_PORT", "65536"),
        ("GRADING_WEB_PORT", "web"),
        ("GRADING_LOG_LEVEL", "LOUD"),
        ("GRADING_LTI_GATEWAY_URL", "ftp://gateway"),
        ("GRADING_LTI_GATEWAY_URL", "http://user:pw@gateway"),
        ("GRADING_LTI_GATEWAY_URL", "http://gateway/?tool=studio"),
        ("GRADING_LTI_GATEWAY_TIMEOUT_SECONDS", "nan"),
        ("GRADING_DATABASE_TIMEOUT_SECONDS", "-1"),
        ("GRADING_DATABASE_URL", "mysql://grading:secret-pw@db/x"),
    ],
)
def test_a_bad_setting_is_refused_with_its_name(name: str, value: str) -> None:
    with pytest.raises(ConfigError) as raised:
        WebSettings.from_env({name: value})
    assert name in str(raised.value)
    assert "secret-pw" not in str(raised.value)


# --- /health (OPS-03) -----------------------------------------------------------------------------


def test_health_counts_the_workers_seen_recently() -> None:
    heartbeats = Heartbeats(2)
    answer = client(heartbeats=heartbeats).get("/health")
    assert answer.status_code == 200
    body = answer.json()
    assert body["status"] == "ok" and body["service"] == "grading-web"
    assert (body["database"], body["workers_recent"]) == ("ok", 2)
    assert body["version"]
    assert heartbeats.asked == [120]
    assert set(body) == {"status", "service", "version", "database", "workers_recent"}


def test_health_without_a_database_is_degraded_not_an_error() -> None:
    body = client().get("/health").json()
    assert (body["status"], body["database"], body["workers_recent"]) == (
        "degraded",
        "not_configured",
        None,
    )


def test_health_with_a_database_that_does_not_answer_is_degraded() -> None:
    answer = client(heartbeats=Heartbeats(None)).get("/health")
    assert answer.status_code == 200
    assert answer.json()["database"] == "unreachable"
    assert answer.json()["status"] == "degraded"


def test_health_needs_no_session() -> None:
    sessions = Sessions(MENTOR)
    client(sessions=sessions).get("/health")
    assert sessions.cookies == []


# --- the session (SEC-01, SEC-02, EXT-07) and the error shape (UI-05) ---------------------------


def test_a_mentor_sees_their_role_and_course_and_nothing_else() -> None:
    sessions = Sessions(MENTOR)
    answer = client(COOKIE, sessions=sessions).get("/api/session")
    assert answer.status_code == 200
    assert answer.json() == {
        "role": "mentor",
        "course": {"id": "6", "title": "Demo course"},
        "csrf_token": csrf_token(COOKIE),
    }
    assert answer.headers["Cache-Control"] == "no-store"
    assert sessions.cookies == [COOKIE]
    assert "mentor-sub-1" not in answer.text
    assert (
        COOKIE not in answer.text
    )  # the token is derived from the cookie, never the cookie


def test_the_csrf_token_differs_per_session() -> None:
    first = client(COOKIE, sessions=Sessions(MENTOR)).get("/api/session").json()
    second = client("other-cookie_2", sessions=Sessions(MENTOR)).get("/api/session")
    assert first["csrf_token"] != second.json()["csrf_token"]


def test_no_cookie_is_a_401_in_the_error_shape() -> None:
    sessions = Sessions(MENTOR)
    answer = client(sessions=sessions).get("/api/session")
    assert answer.status_code == 401
    message, hint = messages.ERRORS["session_ended"]
    assert answer.json() == {"code": "session_ended", "message": message, "hint": hint}
    assert answer.headers["Cache-Control"] == "no-store"
    assert sessions.cookies == []


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "session_ended"),
        (403, "session_wrong_tool"),
        (403, "not_allowed"),  # a learner (EXT-07)
        (503, "gateway_unavailable"),
    ],
)
def test_a_refusal_of_the_gateway_is_answered_in_the_error_shape(
    status: int, code: str
) -> None:
    refusal = AccessRefused(status, code, messages.ERRORS[code][0])
    answer = client(COOKIE, sessions=Sessions(refusal)).get("/api/session")
    assert answer.status_code == status
    assert answer.json() == {
        "code": code,
        "message": messages.ERRORS[code][0],
        "hint": messages.ERRORS[code][1],
    }


def test_without_a_gateway_every_session_route_is_a_503() -> None:
    answer = client(COOKIE).get("/api/session")
    assert answer.status_code == 503
    assert answer.json()["code"] == "gateway_not_configured"


def test_every_code_of_the_session_client_has_a_message_and_a_hint() -> None:
    for code in MESSAGE_CODES:
        message, hint = messages.ERRORS[code]
        assert message.endswith(".") and hint.endswith(".")


@pytest.fixture
def fake_gateway() -> Iterator[tuple[list[str], str]]:
    asked: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - the name http.server looks for
            asked.append(self.path)
            body = json.dumps(
                {
                    "tool": "grading",
                    "launch": {
                        "iss": ISS,
                        "sub": "mentor-sub-1",
                        "role": "mentor",
                        "context": {"id": "6", "title": "Demo course"},
                    },
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield asked, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_grading_asks_the_gateway_for_its_own_tool(
    fake_gateway: tuple[list[str], str],
) -> None:
    asked, url = fake_gateway
    principal = GatewaySessions(url, timeout_seconds=2.0).session(COOKIE)
    assert principal == MENTOR
    [path] = asked
    assert urlsplit(path).path == "/lti/session"
    assert parse_qs(urlsplit(path).query) == {"tool": ["grading"]}


# --- the request log (OPS-04) ---------------------------------------------------------------------


def _log_lines(**kwargs: Any) -> tuple[TestClient, io.StringIO]:
    stream = io.StringIO()
    configure_logging("INFO", stream)
    return client(**kwargs), stream


def test_a_request_is_logged_with_its_route_user_and_course_only() -> None:
    web, stream = _log_lines(sessions=Sessions(MENTOR))
    web.cookies.set(SESSION_COOKIE, COOKIE)
    web.get("/api/session?secret=query-value", headers={"X-Request-Id": "abcdef12-req"})
    [line] = [json.loads(x) for x in stream.getvalue().splitlines()]
    assert line["event"] == "request" and line["request_id"] == "abcdef12-req"
    assert (line["action"], line["status"]) == ("GET /api/session", 200)
    assert (line["user"], line["course"]) == ("mentor-sub-1", "6")
    assert COOKIE not in stream.getvalue() and "query-value" not in stream.getvalue()
    assert (
        csrf_token(COOKIE) not in stream.getvalue()
    )  # the session answer's token is not logged


def test_an_unmatched_path_is_logged_without_the_path() -> None:
    web, stream = _log_lines()
    web.get("/a/learner-name/here")
    [line] = [json.loads(x) for x in stream.getvalue().splitlines()]
    assert line["action"] == "unmatched" and "learner-name" not in stream.getvalue()


def test_a_request_id_that_is_not_ours_is_replaced() -> None:
    web, _ = _log_lines()
    answer = web.get("/health", headers={"X-Request-Id": "bad id\nwith a line"})
    assert answer.headers["X-Request-Id"] != "bad id\nwith a line"
    assert len(answer.headers["X-Request-Id"]) == 36


def test_no_interactive_documents_are_served() -> None:
    web = client()
    assert web.get("/docs").status_code == 404
    assert web.get("/openapi.json").status_code == 404


@pytest.fixture(autouse=True)
def _quiet_logs() -> Iterator[None]:
    yield
    logging.getLogger("grading").handlers.clear()


def test_a_database_address_that_does_not_answer_is_unreachable() -> None:
    """The real lookup, pointed at a port where nothing listens; its error text is not kept."""
    pytest.importorskip("psycopg")
    settings = WebSettings(
        database_url="postgresql://grading:secret-pw@127.0.0.1:1/learnops",
        database_timeout_seconds=1.0,
    )
    answer = TestClient(create_app(settings)).get("/health")
    assert answer.json()["database"] == "unreachable"
    assert "secret-pw" not in answer.text

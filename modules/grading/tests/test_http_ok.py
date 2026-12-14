"""FR-G-02, the http_ok check (PRD C3.5; design §9.3): the demo URL must return HTTP 2xx within 10 s.

It runs no learner code and only ever connects to a public address it has checked itself. These
tests use a fake resolver and a fake fetch, apart from one local server that shows the pinned
connection sends the right Host header. Nothing here reaches the internet.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from grading.http_ok import (
    HttpOkResult,
    check_http_ok,
    fetch_pinned,
    is_public_address,
)

PUBLIC = "93.184.215.14"


class Network:
    """A scripted resolver and fetch. `answers` maps a URL to (status, Location header)."""

    def __init__(
        self, answers: dict[str, Any], names: dict[str, list[str]] | None = None
    ):
        self.answers = answers
        self.names = names or {}
        self.fetched: list[tuple[str, str, int, str, str]] = []

    def resolve(self, host: str, port: int) -> list[str]:
        if host in self.names:
            return self.names[host]
        if host.startswith("missing"):
            raise OSError("no such name")
        return [PUBLIC]

    def fetch(
        self, ip: str, host: str, port: int, scheme: str, target: str, timeout: float
    ) -> tuple[int, str | None]:
        self.fetched.append((ip, host, port, scheme, target))
        found = self.answers[f"{scheme}://{host}{target}"]
        if isinstance(found, BaseException):
            raise found
        return found


def check(url: str, network: Network, **options: Any) -> HttpOkResult:
    return check_http_ok(url, resolver=network.resolve, fetch=network.fetch, **options)


# --- pass and fail ------------------------------------------------------------------------------


@pytest.mark.parametrize("status", [200, 204, 299])
def test_a_2xx_answer_passes(status: int) -> None:
    network = Network({"https://demo.example.org/app?x=1": (status, None)})
    result = check("https://demo.example.org/app?x=1#part", network)
    assert (result.result, result.reason_code, result.status) == ("pass", None, status)
    assert network.fetched == [(PUBLIC, "demo.example.org", 443, "https", "/app?x=1")]


def test_an_empty_path_is_asked_as_slash() -> None:
    network = Network({"http://demo.example.org/": (200, None)})
    assert check("http://demo.example.org", network).result == "pass"
    assert network.fetched[0][2] == 80


@pytest.mark.parametrize("status", [404, 500, 199, 304])
def test_another_status_fails(status: int) -> None:
    result = check(
        "https://demo.example.org/",
        Network({"https://demo.example.org/": (status, None)}),
    )
    assert (result.result, result.reason_code, result.status) == (
        "fail",
        "status_not_2xx",
        status,
    )


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (TimeoutError("slow"), "timeout"),
        (ConnectionRefusedError("no"), "connect_failed"),
        (OSError("x"), "connect_failed"),
    ],
)
def test_a_demo_that_does_not_answer_fails(failure: BaseException, reason: str) -> None:
    result = check(
        "https://demo.example.org/", Network({"https://demo.example.org/": failure})
    )
    assert (result.result, result.reason_code, result.status) == ("fail", reason, None)


def test_a_name_that_does_not_resolve_fails() -> None:
    result = check("https://missing.example.org/", Network({}))
    assert (result.result, result.reason_code) == ("fail", "name_not_resolved")


def test_the_whole_check_has_one_deadline() -> None:
    now = [0.0]
    timeouts: list[float] = []

    def slow_fetch(
        ip: str, host: str, port: int, scheme: str, target: str, timeout: float
    ) -> tuple[int, str | None]:
        timeouts.append(timeout)
        now[0] += 6.0
        return (302, "/next")

    result = check_http_ok(
        "https://demo.example.org/",
        resolver=lambda h, p: [PUBLIC],
        fetch=slow_fetch,
        clock=lambda: now[0],
    )
    assert (result.result, result.reason_code) == ("fail", "timeout")
    assert timeouts == [10.0, 4.0]


# --- refused before connecting -------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "ftp://demo.example.org/",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "demo.example.org",
        "",
        "https://",
        "https://user:pw@demo.example.org/",
        "https://demo.example.org:99999/",
        None,
        5,
    ],
)
def test_a_url_that_is_not_plain_http_is_an_error(url: Any) -> None:
    network = Network({})
    result = check(url, network)
    assert (result.result, result.reason_code) == ("error", "not_http_url")
    assert network.fetched == []


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "198.18.0.1",
        "224.0.0.1",
        "240.0.0.1",
        "255.255.255.255",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "64:ff9b::7f00:1",
        "64:ff9b::a00:1",
        "2002:7f00:1::1",
        "fe80::1%eth0",
        "not-an-address",
    ],
)
def test_an_address_that_is_not_public_is_refused(address: str) -> None:
    assert not is_public_address(address)
    network = Network({}, names={"demo.example.org": [address]})
    result = check("https://demo.example.org/", network)
    assert (result.result, result.reason_code) == ("error", "address_not_public")
    assert network.fetched == []


@pytest.mark.parametrize(
    "address", ["93.184.215.14", "8.8.8.8", "2606:4700::1", "64:ff9b::808:808"]
)
def test_a_public_address_is_allowed(address: str) -> None:
    assert is_public_address(address)


def test_one_private_answer_among_public_ones_refuses_the_name() -> None:
    """A name that also points inside cannot be pinned safely (DNS rebinding)."""
    network = Network({}, names={"demo.example.org": [PUBLIC, "10.0.0.5"]})
    assert (
        check("https://demo.example.org/", network).reason_code == "address_not_public"
    )
    assert network.fetched == []


def test_the_labs_own_ranges_can_be_blocked_too() -> None:
    network = Network({}, names={"demo.example.org": [PUBLIC]})
    result = check("https://demo.example.org/", network, blocked=["93.184.215.0/24"])
    assert result.reason_code == "address_not_public"


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "0x7f.1", "2130706433", "[::1]", "localhost"]
)
def test_numeric_and_local_names_are_refused_with_the_real_resolver(host: str) -> None:
    fetched: list[Any] = []

    def fetch(*args: Any) -> Any:
        fetched.append(args)
        return 200, None

    result = check_http_ok(f"http://{host}/", fetch=fetch)
    assert result.result == "error" and result.reason_code in (
        "address_not_public",
        "not_http_url",
    )
    assert fetched == []


# --- redirects ---------------------------------------------------------------------------------


def test_a_redirect_is_followed_and_checked_again() -> None:
    network = Network(
        {
            "https://demo.example.org/": (301, "https://app.example.net/start"),
            "https://app.example.net/start": (200, None),
        }
    )
    assert check("https://demo.example.org/", network).result == "pass"
    assert [f[1] for f in network.fetched] == ["demo.example.org", "app.example.net"]


def test_a_relative_redirect_stays_on_the_same_host() -> None:
    network = Network(
        {
            "https://demo.example.org/": (302, "/app"),
            "https://demo.example.org/app": (200, None),
        }
    )
    assert check("https://demo.example.org/", network).result == "pass"


def test_a_redirect_to_a_private_address_is_refused() -> None:
    network = Network(
        {"https://demo.example.org/": (302, "http://internal.example.org/admin")},
        names={"internal.example.org": ["10.0.0.2"]},
    )
    result = check("https://demo.example.org/", network)
    assert (result.result, result.reason_code) == ("error", "address_not_public")
    assert len(network.fetched) == 1


def test_a_redirect_to_another_scheme_is_refused() -> None:
    network = Network({"https://demo.example.org/": (302, "file:///etc/passwd")})
    assert check("https://demo.example.org/", network).reason_code == "not_http_url"


def test_more_than_three_redirects_is_an_error() -> None:
    answers: dict[str, Any] = {
        f"https://demo.example.org/{n}": (302, f"/{n + 1}") for n in range(5)
    }
    network = Network(answers)
    result = check("https://demo.example.org/0", network)
    assert (result.result, result.reason_code) == ("error", "too_many_redirects")
    assert len(network.fetched) == 4


def test_a_redirect_without_a_location_fails() -> None:
    network = Network({"https://demo.example.org/": (302, None)})
    assert check("https://demo.example.org/", network).reason_code == "status_not_2xx"


# --- the pinned connection itself --------------------------------------------------------------


def test_the_pinned_connection_goes_to_the_checked_address_with_the_real_host_name() -> (
    None
):
    seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append(self.headers["Host"])
            self.send_response(204)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_port
        assert fetch_pinned(
            "127.0.0.1", "demo.example.org", port, "http", "/x", 2.0
        ) == (204, "/elsewhere")
    finally:
        server.shutdown()
    assert seen == [f"demo.example.org:{port}"]

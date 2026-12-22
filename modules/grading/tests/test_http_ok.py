"""FR-G-02, the http_ok check (PRD C3.5; design §9.3): the demo URL must return HTTP 2xx within 10 s.

It runs no learner code and only ever connects to a public address it has checked itself. These
tests use a fake resolver and a fake fetch, apart from local servers on 127.0.0.1 that show the
pinned connection (the Host header, the TLS name and certificate, the deadline). Nothing here
reaches the internet; the certificates are made for the test and thrown away.
"""

from __future__ import annotations

import contextlib
import datetime
import socket
import ssl
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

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
        # Review on #398: is_global lets these through; only 2000::/3 is allowed for IPv6.
        "::127.0.0.1",
        "::10.0.0.1",
        "::a9fe:a9fe",
        "fec0::1",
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


# --- review on #398: every input gives a result, never an exception ------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"https://{'a' * 64}.example.org/",  # a label over 63 characters
        "https://a..b/",  # an empty label
        "https://\u00e9\u00e9..example/",
    ],
)
def test_a_host_that_is_not_a_dns_name_is_an_error_with_the_real_resolver(
    url: str,
) -> None:
    fetched: list[Any] = []

    def fetch(*args: Any) -> Any:
        fetched.append(args)
        return 200, None

    result = check_http_ok(url, fetch=fetch)
    assert (result.result, result.reason_code) == ("error", "not_http_url")
    assert fetched == []


def test_a_resolver_value_error_is_a_failed_name() -> None:
    def resolve(host: str, port: int) -> list[str]:
        raise UnicodeError("label too long")

    result = check_http_ok("https://demo.example.org/", resolver=resolve)
    assert (result.result, result.reason_code) == ("fail", "name_not_resolved")


def test_a_redirect_that_cannot_be_joined_is_an_error() -> None:
    network = Network({"https://demo.example.org/": (302, "http://[")})
    result = check("https://demo.example.org/", network)
    assert (result.result, result.reason_code) == ("error", "not_http_url")


def test_a_non_ascii_path_and_redirect_are_percent_encoded() -> None:
    network = Network(
        {
            "https://demo.example.org/caf%C3%A9?q=%C3%BC": (302, "/n\u00e4chste"),
            "https://demo.example.org/n%C3%A4chste": (200, None),
        }
    )
    result = check("https://demo.example.org/caf\u00e9?q=\u00fc", network)
    assert result.result == "pass"
    assert [target for *_, target in network.fetched] == [
        "/caf%C3%A9?q=%C3%BC",
        "/n%C3%A4chste",
    ]


def test_an_address_that_cannot_be_sent_is_an_error() -> None:
    network = Network({"https://demo.example.org/": ValueError("InvalidURL")})
    result = check("https://demo.example.org/", network)
    assert (result.result, result.reason_code) == ("error", "not_http_url")


def test_an_answer_after_the_deadline_is_a_timeout_not_a_pass() -> None:
    now = [0.0]

    def fetch(*args: Any) -> tuple[int, str | None]:
        now[0] += 11.0
        return 200, None

    result = check_http_ok(
        "https://demo.example.org/",
        resolver=lambda h, p: [PUBLIC],
        fetch=fetch,
        clock=lambda: now[0],
    )
    assert (result.result, result.reason_code) == ("fail", "timeout")


# --- review on #398: the deadline holds against a server that answers one byte at a time --------


def _local(port: int, tls: ssl.SSLContext | None = None) -> Callable[..., Any]:
    """fetch_pinned sent to a local server instead of the checked (public) address."""

    def fetch(
        ip: str, host: str, _port: int, scheme: str, target: str, timeout: float
    ) -> tuple[int, str | None]:
        return fetch_pinned("127.0.0.1", host, port, scheme, target, timeout, tls)

    return fetch


@contextlib.contextmanager
def _trickle(tls: ssl.SSLContext | None = None) -> Iterator[int]:
    """Sends a 200 answer one byte every 0.2 s: each read is quick, the whole answer is not.
    With `tls`, the same over HTTPS."""
    listener = socket.create_server(("127.0.0.1", 0))
    stop = threading.Event()

    def serve() -> None:
        while not stop.is_set():
            try:
                plain, _ = listener.accept()
                conn = (
                    plain if tls is None else tls.wrap_socket(plain, server_side=True)
                )
            except OSError:
                continue  # includes a client that gave up during the handshake
            with conn:
                try:
                    conn.recv(4096)
                    for byte in b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n":
                        if stop.wait(0.2):
                            return
                        conn.sendall(bytes([byte]))
                except OSError:
                    continue  # the client shut the connection down

    threading.Thread(target=serve, daemon=True).start()
    try:
        yield listener.getsockname()[1]
    finally:
        stop.set()
        listener.close()


@pytest.fixture
def trickle_server() -> Iterator[int]:
    with _trickle() as port:
        yield port


def test_a_slow_trickle_is_a_timeout_at_the_deadline(trickle_server: int) -> None:
    """The whole answer takes about 8 s; each byte comes within the per-read timeout."""
    started = time.monotonic()
    result = check_http_ok(
        "http://demo.lab.invalid/",
        resolver=lambda h, p: [PUBLIC],
        fetch=_local(trickle_server),
        timeout_s=1.0,
    )
    elapsed = time.monotonic() - started
    assert (result.result, result.reason_code) == ("fail", "timeout")
    assert elapsed < 3.0


def test_a_non_ascii_path_reaches_a_real_server_encoded() -> None:
    seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        result = check_http_ok(
            "http://demo.lab.invalid/caf\u00e9",
            resolver=lambda h, p: [PUBLIC],
            fetch=_local(server.server_port),
        )
    finally:
        server.shutdown()
    assert result.result == "pass"
    assert seen == ["/caf%C3%A9"]


# --- review on #398: HTTPS, with a certificate authority made for the test ----------------------

TLS_NAME = "demo.lab.invalid"  # .invalid never resolves: connecting by name would fail


def _cert(
    subject: str,
    key: ec.EllipticCurvePrivateKey,
    issuer: x509.Name | None,
    issuer_key: ec.EllipticCurvePrivateKey,
    ca: bool,
) -> x509.Certificate:
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)])
    now = datetime.datetime.now(datetime.UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer or name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        # Python 3.13+ verifies in strict mode (VERIFY_X509_STRICT): a certificate needs both
        # identifiers and a key usage ("Missing Authority Key Identifier", then "CA cert does not
        # include key usage extension"), so the test authority is built the way a real one is.
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
            critical=False,
        )
    )
    builder = builder.add_extension(
        x509.KeyUsage(
            digital_signature=not ca,
            content_commitment=False,
            key_encipherment=False,
            data_encipherment=False,
            key_agreement=False,
            key_cert_sign=ca,
            crl_sign=ca,
            encipher_only=False,
            decipher_only=False,
        ),
        critical=True,
    )
    if not ca:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.DNSName(subject)]), critical=False
        )
    return builder.sign(issuer_key, hashes.SHA256())


def _tls_contexts(tmp_path: Path) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    """A server context with a certificate for TLS_NAME, and a client context that trusts the
    authority that signed it."""
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _cert("LearnOps test CA", ca_key, None, ca_key, ca=True)
    key = ec.generate_private_key(ec.SECP256R1())
    leaf = _cert(TLS_NAME, key, ca.subject, ca_key, ca=False)
    cert_file, key_file = tmp_path / "leaf.pem", tmp_path / "leaf.key"
    cert_file.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert_file, key_file)
    client_tls = ssl.create_default_context(
        cadata=ca.public_bytes(serialization.Encoding.PEM).decode("ascii")
    )
    return server_tls, client_tls


@pytest.fixture
def tls_server(tmp_path: Path) -> Iterator[tuple[int, ssl.SSLContext, list[str]]]:
    """An HTTPS server on 127.0.0.1 for TLS_NAME, a client context that trusts its authority,
    and the TLS names the clients asked for (SNI)."""
    server_tls, client_tls = _tls_contexts(tmp_path)
    names: list[str] = []
    server_tls.sni_callback = lambda sock, name, ctx: names.append(str(name))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    class TLSServer(ThreadingHTTPServer):
        def get_request(self) -> tuple[socket.socket, Any]:
            sock, address = super().get_request()
            return server_tls.wrap_socket(sock, server_side=True), address

        def handle_error(self, request: Any, client_address: Any) -> None:
            pass  # a client that refuses the certificate is expected here

    server = TLSServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port, client_tls, names
    server.shutdown()


def test_https_goes_to_the_checked_address_with_the_real_name(
    tls_server: tuple[int, ssl.SSLContext, list[str]],
) -> None:
    port, client_tls, names = tls_server
    assert fetch_pinned("127.0.0.1", TLS_NAME, port, "https", "/", 5.0, client_tls) == (
        204,
        None,
    )
    assert names == [TLS_NAME]


def test_https_refuses_a_certificate_the_system_does_not_trust(
    tls_server: tuple[int, ssl.SSLContext, list[str]],
) -> None:
    port, _, _ = tls_server
    with pytest.raises(ssl.SSLCertVerificationError):
        fetch_pinned("127.0.0.1", TLS_NAME, port, "https", "/", 5.0)


def test_https_refuses_a_certificate_for_another_name(
    tls_server: tuple[int, ssl.SSLContext, list[str]],
) -> None:
    port, client_tls, _ = tls_server
    with pytest.raises(ssl.SSLCertVerificationError):
        fetch_pinned(
            "127.0.0.1", "other.lab.invalid", port, "https", "/", 5.0, client_tls
        )


def test_a_slow_trickle_over_https_is_a_timeout_at_the_deadline(tmp_path: Path) -> None:
    """Most demo links are HTTPS: the deadline must hold after the TLS handshake too (review on
    #398: the watchdog was watching the socket wrap_socket had emptied)."""
    server_tls, client_tls = _tls_contexts(tmp_path)
    with _trickle(server_tls) as port:
        started = time.monotonic()
        result = check_http_ok(
            f"https://{TLS_NAME}/",
            resolver=lambda h, p: [PUBLIC],
            fetch=_local(port, client_tls),
            timeout_s=1.0,
        )
        elapsed = time.monotonic() - started
    assert (result.result, result.reason_code) == ("fail", "timeout")
    assert elapsed < 3.0

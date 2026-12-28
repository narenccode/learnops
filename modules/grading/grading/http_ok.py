"""The http_ok check (PRD C3.5, FR-G-02; design §9.3): the demo URL from a submission must return
HTTP 2xx within 10 s.

It runs no learner code and runs outside the sandbox, so it guards itself against being pointed
inside the lab (design §9.3):
* only http and https URLs, with no user or password in the address;
* the name is resolved once and every address it gives must be public (`ipaddress` `is_global`),
  after unpacking IPv4-mapped and NAT64 IPv6 forms and normalising numeric IPv4 forms such as
  `0x7f.1` or `2130706433`; an IPv6 address must also be global unicast (`2000::/3`), so the old
  IPv4-compatible and site-local forms are refused; one non-public answer refuses the name (DNS
  rebinding);
* the connection goes to the address that was checked, with the real host name for `Host` and
  for the certificate, so the name is never resolved again in between;
* at most 3 redirects, each checked again the same way; one deadline for the whole check, which a
  watchdog enforces by shutting the connection down, so a server that answers one byte at a time
  cannot hold it longer (review on #398); no proxy; no response body is read; only the status and
  the time are kept.

The URL and the demo server are the learner's, so every input gives a result and never raises: a
host name that is not a valid DNS name, or an address Python cannot send, is `error`; a non-ASCII
path or query is percent-encoded, as a browser would (review on #398).

`fail` means the demo does not work (a status other than 2xx, a timeout, a refused connection, a
name that does not resolve). `error` means the check refused to run, and never counts as a pass.
Known limitation: the operating system's name lookup has no timeout of its own.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final, Literal
from urllib.parse import quote, urljoin, urlsplit

TIMEOUT_S: Final = 10.0  # PRD C3.5
MAX_REDIRECTS: Final = 3  # design §6.3, GRADING_HTTP_OK_MAX_REDIRECTS default
_REDIRECTS: Final = frozenset({301, 302, 303, 307, 308})
_NAT64: Final = ipaddress.IPv6Network("64:ff9b::/96")
_GLOBAL_UNICAST: Final = ipaddress.IPv6Network("2000::/3")
# Characters a request target may hold as they are (RFC 3986 reserved and unreserved, and `%`).
_TARGET_SAFE: Final = "/?#[]@!$&'()*+,;=:-._~%"
_HEADERS: Final = {"User-Agent": "LearnOps-http_ok", "Accept": "*/*"}

Result = Literal["pass", "fail", "error"]
Reason = Literal[
    "status_not_2xx",
    "timeout",
    "connect_failed",
    "name_not_resolved",
    "not_http_url",
    "address_not_public",
    "too_many_redirects",
]
Resolver = Callable[[str, int], list[str]]
Fetch = Callable[[str, str, int, str, str, float], tuple[int, "str | None"]]


@dataclass(frozen=True)
class HttpOkResult:
    result: Result
    reason_code: Reason | None  # None on pass
    status: int | None  # the last HTTP status, if any answer came
    duration_ms: int


@dataclass(frozen=True)
class _Target:
    scheme: str
    host: str
    port: int
    request_target: str  # path and query; never the fragment


def check_http_ok(
    url: object,
    *,
    resolver: Resolver | None = None,
    fetch: Fetch | None = None,
    blocked: Iterable[str] = (),
    timeout_s: float = TIMEOUT_S,
    max_redirects: int = MAX_REDIRECTS,
    clock: Callable[[], float] = time.monotonic,
) -> HttpOkResult:
    """Check one demo URL. `blocked` adds networks to refuse, such as the lab's own ranges."""
    resolve = _resolve if resolver is None else resolver
    get = fetch_pinned if fetch is None else fetch
    extra = [ipaddress.ip_network(net, strict=False) for net in blocked]
    started = clock()
    deadline = started + timeout_s
    status: int | None = None

    def done(result: Result, reason: Reason | None) -> HttpOkResult:
        return HttpOkResult(result, reason, status, int((clock() - started) * 1000))

    current = url
    for hop in range(max_redirects + 1):
        target = _target(current)
        if target is None:
            return done("error", "not_http_url")
        try:
            addresses = _addresses(target.host, target.port, resolve)
        except (OSError, ValueError):  # UnicodeError is a ValueError
            return done("fail", "name_not_resolved")
        if not addresses or not all(is_public_address(a, extra) for a in addresses):
            return done("error", "address_not_public")
        remaining = deadline - clock()
        if remaining <= 0:
            return done("fail", "timeout")
        try:
            status, location = get(
                addresses[0],
                target.host,
                target.port,
                target.scheme,
                target.request_target,
                remaining,
            )
        except TimeoutError:
            return done("fail", "timeout")
        except (OSError, http.client.HTTPException):
            if clock() >= deadline:
                return done("fail", "timeout")
            return done("fail", "connect_failed")
        except (
            ValueError
        ):  # http.client refused to send it (InvalidURL, an encoding error)
            return done("error", "not_http_url")
        if clock() > deadline:
            return done("fail", "timeout")
        if 200 <= status <= 299:
            return done("pass", None)
        if status not in _REDIRECTS or not location:
            return done("fail", "status_not_2xx")
        if hop == max_redirects:
            return done("error", "too_many_redirects")
        assert isinstance(current, str)
        try:
            current = urljoin(current, location)
        except ValueError:  # for example `http://[`
            return done("error", "not_http_url")
    return done("error", "too_many_redirects")  # not reached: the loop returns


def is_public_address(
    text: str, blocked: Iterable[ipaddress.IPv4Network | ipaddress.IPv6Network] = ()
) -> bool:
    """True only for a globally routable address that is not in `blocked`."""
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        elif address in _NAT64:
            address = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        elif address not in _GLOBAL_UNICAST:
            return False  # e.g. ::127.0.0.1 or fec0::1, which is_global lets through
    # is_global is True for some multicast ranges; design §9.3 refuses multicast too.
    if not address.is_global or address.is_multicast:
        return False
    return not any(address in net for net in blocked)


def fetch_pinned(
    ip: str,
    host: str,
    port: int,
    scheme: str,
    request_target: str,
    timeout: float,
    tls: ssl.SSLContext | None = None,
) -> tuple[int, str | None]:
    """One GET to `ip`, with `host` for the Host header and the certificate. No proxy, no body
    read. Returns the status and the Location header. `timeout` is the whole exchange: when it
    runs out, the watchdog shuts the socket down and TimeoutError is raised. `tls` is for tests
    only (a local certificate authority); the default checks certificates against the system."""
    watchdog = _Watchdog(timeout)
    connection: http.client.HTTPConnection
    if scheme == "https":
        connection = _PinnedHTTPS(ip, host, port, timeout, watchdog, tls)
    else:
        connection = _PinnedHTTP(ip, host, port, timeout, watchdog)
    watchdog.start()
    try:
        connection.request("GET", request_target, headers=_HEADERS)
        response = connection.getresponse()
        return response.status, response.getheader("Location")
    except (OSError, http.client.HTTPException):
        if watchdog.fired:
            raise TimeoutError("the check ran out of time") from None
        raise
    finally:
        watchdog.cancel()
        connection.close()


class _Watchdog:
    """Shuts every socket it watches down when the time runs out. A socket's own timeout applies
    to each read, so a server sending one byte a second would never trip it (review on #398)."""

    def __init__(self, seconds: float) -> None:
        self._sockets: list[socket.socket] = []
        self._lock = threading.Lock()
        self.fired = False
        self._timer = threading.Timer(max(seconds, 0.0), self._fire)
        self._timer.daemon = True

    def start(self) -> None:
        self._timer.start()

    def cancel(self) -> None:
        self._timer.cancel()

    def watch(self, sock: socket.socket) -> None:
        with self._lock:
            self._sockets.append(sock)
            if self.fired:
                _shut(sock)

    def _fire(self) -> None:
        with self._lock:
            self.fired = True
            for sock in self._sockets:
                _shut(sock)


def _shut(sock: socket.socket) -> None:
    try:
        # Wakes a blocked read, which close() may not. The plain socket's shutdown, also for an
        # SSLSocket: SSLSocket.shutdown would drop its TLS state under the reading thread.
        socket.socket.shutdown(sock, socket.SHUT_RDWR)
    except OSError:
        pass  # already closed


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(
        self, ip: str, host: str, port: int, timeout: float, watchdog: _Watchdog
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self._ip = ip
        self._watchdog = watchdog

    def connect(self) -> None:
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)
        self._watchdog.watch(self.sock)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(
        self,
        ip: str,
        host: str,
        port: int,
        timeout: float,
        watchdog: _Watchdog,
        tls: ssl.SSLContext | None,
    ) -> None:
        # Certificates and the host name are always checked.
        self._tls = ssl.create_default_context() if tls is None else tls
        super().__init__(host, port, timeout=timeout, context=self._tls)
        self._ip = ip
        self._watchdog = watchdog

    def connect(self) -> None:
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        # wrap_socket moves the connection into the SSLSocket and leaves `raw` empty, so the
        # watchdog watches the SSLSocket, from before the handshake (review on #398).
        tls_sock = self._tls.wrap_socket(
            raw, server_hostname=self.host, do_handshake_on_connect=False
        )
        self.sock = tls_sock
        self._watchdog.watch(tls_sock)
        tls_sock.do_handshake()


def _target(url: object) -> _Target | None:
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    host = _dns_name(parts.hostname)
    if scheme not in ("http", "https") or not host:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    path = parts.path or "/"
    request_target = f"{path}?{parts.query}" if parts.query else path
    if any(char.isspace() or not char.isprintable() for char in request_target):
        return None
    # A non-ASCII path or query (`/café`) is percent-encoded, as a browser would send it.
    request_target = quote(request_target, safe=_TARGET_SAFE)
    default = 443 if scheme == "https" else 80
    return _Target(scheme, host, default if port is None else port, request_target)


def _dns_name(host: str | None) -> str | None:
    """The host in its ASCII (IDNA) form, or None if it is not a valid name: an empty label
    (`a..b`), a label over 63 characters, or one the IDNA codec refuses. An IPv6 literal is kept."""
    if not host:
        return None
    if ":" in host:
        return host
    try:
        name = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return (
        name
        if all(0 < len(label) <= 63 for label in name.rstrip(".").split("."))
        else None
    )


def _addresses(host: str, port: int, resolve: Resolver) -> list[str]:
    """A literal or numeric address is used as it is; anything else is resolved once."""
    numeric = _numeric_ipv4(host)
    if numeric is not None:
        return [numeric]
    try:
        return [str(ipaddress.ip_address(host))]
    except ValueError:
        return list(dict.fromkeys(resolve(host, port)))


def _numeric_ipv4(host: str) -> str | None:
    """The inet_aton forms: one to four parts, each decimal, octal (leading 0) or hex (0x)."""
    parts = host.split(".")
    if not 1 <= len(parts) <= 4:
        return None
    values: list[int] = []
    for part in parts:
        try:
            if part.lower().startswith("0x"):
                values.append(int(part[2:], 16))
            elif len(part) > 1 and part.startswith("0"):
                values.append(int(part, 8))
            else:
                values.append(int(part, 10) if part.isdigit() else -1)
        except ValueError:
            return None
    if any(value < 0 for value in values):
        return None
    *head, last = values
    if any(value > 255 for value in head) or last >= 256 ** (5 - len(values)):
        return None
    number = sum(value << (8 * (3 - index)) for index, value in enumerate(head)) + last
    return str(ipaddress.IPv4Address(number))


def _resolve(host: str, port: int) -> list[str]:
    answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in answers]

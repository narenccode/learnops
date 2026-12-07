"""The http_ok check (PRD C3.5, FR-G-02; design §9.3): the demo URL from a submission must return
HTTP 2xx within 10 s.

It runs no learner code and runs outside the sandbox, so it guards itself against being pointed
inside the lab (design §9.3):
* only http and https URLs, with no user or password in the address;
* the name is resolved once and every address it gives must be public (`ipaddress` `is_global`),
  after unpacking IPv4-mapped and NAT64 IPv6 forms and normalising numeric IPv4 forms such as
  `0x7f.1` or `2130706433`; one non-public answer refuses the name (DNS rebinding);
* the connection goes to the address that was checked, with the real host name for `Host` and
  for the certificate, so the name is never resolved again in between;
* at most 3 redirects, each checked again the same way; one deadline for the whole check; no
  proxy; no response body is read; only the status and the time are kept.

`fail` means the demo does not work (a status other than 2xx, a timeout, a refused connection, a
name that does not resolve). `error` means the check refused to run, and never counts as a pass.
Known limitation: the operating system's name lookup has no timeout of its own.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final, Literal
from urllib.parse import urljoin, urlsplit

TIMEOUT_S: Final = 10.0  # PRD C3.5
MAX_REDIRECTS: Final = 3  # design §6.3, GRADING_HTTP_OK_MAX_REDIRECTS default
_REDIRECTS: Final = frozenset({301, 302, 303, 307, 308})
_NAT64: Final = ipaddress.IPv6Network("64:ff9b::/96")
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
        except OSError:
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
            return done("fail", "connect_failed")
        if 200 <= status <= 299:
            return done("pass", None)
        if status not in _REDIRECTS or not location:
            return done("fail", "status_not_2xx")
        if hop == max_redirects:
            return done("error", "too_many_redirects")
        assert isinstance(current, str)
        current = urljoin(current, location)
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
    # is_global is True for some multicast ranges; design §9.3 refuses multicast too.
    if not address.is_global or address.is_multicast:
        return False
    return not any(address in net for net in blocked)


def fetch_pinned(
    ip: str, host: str, port: int, scheme: str, request_target: str, timeout: float
) -> tuple[int, str | None]:
    """One GET to `ip`, with `host` for the Host header and the certificate. No proxy, no body
    read. Returns the status and the Location header."""
    connection: http.client.HTTPConnection
    if scheme == "https":
        connection = _PinnedHTTPS(ip, host, port, timeout)
    else:
        connection = _PinnedHTTP(ip, host, port, timeout)
    try:
        connection.request("GET", request_target, headers=_HEADERS)
        response = connection.getresponse()
        return response.status, response.getheader("Location")
    finally:
        connection.close()


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, ip: str, host: str, port: int, timeout: float) -> None:
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self) -> None:
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, ip: str, host: str, port: int, timeout: float) -> None:
        self._tls = ssl.create_default_context()  # certificates always checked
        super().__init__(host, port, timeout=timeout, context=self._tls)
        self._ip = ip

    def connect(self) -> None:
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._tls.wrap_socket(raw, server_hostname=self.host)


def _target(url: object) -> _Target | None:
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    host = parts.hostname
    if scheme not in ("http", "https") or not host:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    path = parts.path or "/"
    request_target = f"{path}?{parts.query}" if parts.query else path
    if any(char.isspace() for char in request_target):
        return None
    default = 443 if scheme == "https" else 80
    return _Target(scheme, host, default if port is None else port, request_target)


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

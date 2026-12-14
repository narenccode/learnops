"""CSRF protection for requests that change something after a launch (PRD SEC-09; ADR 0001 OI-20).

The token is derived from the session token, so it lives exactly as long as the session and
needs no storage. `GET /lti/session` returns it. The tool's page reads it there and sends it back
in `CSRF_HEADER` on every request that changes something. A page on another site can make the
browser send the cookie, but cannot read the token.

A tool's web API passes `csrf_ok` the token from the gateway's session answer, and the header and
`Origin` of the request it received. It refuses the request unless the answer is True.
"""

from __future__ import annotations

import hashlib
import hmac
from urllib.parse import urlsplit

CSRF_HEADER = "X-LearnOps-CSRF"
_PURPOSE = b"learnops-csrf-v1"
_DEFAULT_PORTS = {"https": 443, "http": 80}


def csrf_token(session_token: str) -> str:
    """The CSRF token of a session. It differs from the session token and from its stored hash."""
    key = session_token.encode("utf-8", "surrogatepass")
    return hmac.new(key, _PURPOSE, hashlib.sha256).hexdigest()


def _origin(url: str) -> tuple[str, str, int] | None:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:  # a port that is not a number, or a broken address
        return None
    if parts.scheme not in _DEFAULT_PORTS or not parts.hostname:
        return None
    return parts.scheme, parts.hostname, port or _DEFAULT_PORTS[parts.scheme]


def csrf_ok(
    *, expected: str, header: str | None, origin: str | None, base_url: str
) -> bool:
    """True when the header carries the session's token and the request came from our own site.

    `base_url` is the address users open (the gateway's `GATEWAY_BASE_URL`). A missing `Origin`
    is refused: browsers send it on every request that changes something.
    """
    ours = _origin(base_url)
    if (
        not expected
        or not header
        or not origin
        or ours is None
        or _origin(origin) != ours
    ):
        return False
    # Bytes, not text: compare_digest raises TypeError on non-ASCII strings.
    return hmac.compare_digest(
        header.encode("utf-8", "surrogatepass"),
        expected.encode("utf-8", "surrogatepass"),
    )

"""The HTTP call to the gateway and the checks on its answer."""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

# The cookie the gateway sets (ADR 0001 section 8.2).
SESSION_COOKIE = "__Host-learnops-session"
ROLES = frozenset({"mentor", "administrator"})
_CONTEXT_ID = re.compile(r"[1-9][0-9]*")  # B3 section 3.1
_COOKIE_VALUE = re.compile(
    r"[A-Za-z0-9_-]{1,256}"
)  # what `secrets.token_urlsafe` makes
_MAX_ANSWER_BYTES = 64 * 1024


class AccessRefused(Exception):
    """A request is not allowed or cannot be checked. `code` is stable: `session_ended`,
    `not_allowed`, `wrong_tool`, `gateway_not_set_up`, `gateway_unavailable`, `gateway_bad_answer`."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Principal:
    """The verified session of one request. No name and no email."""

    iss: str
    sub: str
    role: str
    context_id: str


class SessionSource(Protocol):
    def session(self, cookie: str) -> Principal:
        """The principal for a session cookie value, or raise `AccessRefused`."""
        ...


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return (
            None  # a redirect is an answer we did not expect: it ends in an HTTPError
        )


class GatewaySessions:
    def __init__(self, base_url: str, tool: str, *, timeout_seconds: float) -> None:
        self._tool = tool
        self._url = f"{base_url.rstrip('/')}/lti/session?tool={tool}"
        self._timeout = timeout_seconds
        # No proxy: the session cookie goes to the gateway only, never to an http_proxy.
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirects
        )

    def session(self, cookie: str) -> Principal:
        if not _COOKIE_VALUE.fullmatch(cookie):
            raise AccessRefused(401, "session_ended")
        request = urllib.request.Request(  # noqa: S310 - the caller checks the address's scheme
            self._url, headers={"Cookie": f"{SESSION_COOKIE}={cookie}"}
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise AccessRefused(503, "gateway_unavailable")
                raw = response.read(_MAX_ANSWER_BYTES + 1)
        except urllib.error.HTTPError as error:
            raise _from_error(error) from None
        except (
            OSError,
            http.client.HTTPException,
        ):  # URLError and timeouts are OSErrors
            raise AccessRefused(503, "gateway_unavailable") from None
        return self._principal(raw)

    def _principal(self, raw: bytes) -> Principal:
        try:
            if len(raw) > _MAX_ANSWER_BYTES:
                raise ValueError("too long")
            body = json.loads(raw)
            launch = body["launch"]
            if body["tool"] != self._tool:
                raise ValueError("another tool")
            values = (
                launch["iss"],
                launch["sub"],
                launch["role"],
                launch["context"]["id"],
            )
            if not all(isinstance(v, str) and v for v in values):
                raise ValueError("a field is not text")
            iss, sub, role, context_id = values
            if not _CONTEXT_ID.fullmatch(context_id):
                raise ValueError("not a course id")
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise AccessRefused(503, "gateway_bad_answer") from None
        if (
            role == "learner"
        ):  # the gateway refuses it first; this is the second check (EXT-07)
            raise AccessRefused(403, "not_allowed")
        if role not in ROLES:
            raise AccessRefused(503, "gateway_bad_answer")
        return Principal(iss, sub, role, context_id)


def _from_error(error: urllib.error.HTTPError) -> AccessRefused:
    try:
        body = json.loads(error.read(_MAX_ANSWER_BYTES))
        code = body.get("error") if isinstance(body, dict) else None
    except (ValueError, OSError, http.client.HTTPException, RecursionError):
        code = None
    if error.code == 401:
        return AccessRefused(401, "session_ended")
    if error.code == 403:
        wrong = code == "session_wrong_tool"
        return AccessRefused(403, "wrong_tool" if wrong else "not_allowed")
    if error.code == 404 and code == "tool_unknown":
        return AccessRefused(503, "gateway_not_set_up")
    return AccessRefused(503, "gateway_unavailable")

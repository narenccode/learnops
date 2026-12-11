"""Who is asking: the LTI session of the gateway, read for every Studio request (PRD SEC-02, FR-S-10).

Studio does no LTI itself (design section 9, SEC-01). The gateway in `libs/lti/gateway` verifies the
launch, keeps the server-side session and sets the session cookie; this module only asks it
`GET /lti/session?tool=studio` with that cookie and trusts nothing it cannot check again:
the answer must be a B3 launch result for the Studio tool, with a mentor or administrator role.
"""

import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from studio import messages

# The cookie the gateway sets (ADR 0001 section 8.2). The browser sends it to Studio because both
# are served from the one host behind the reverse proxy.
SESSION_COOKIE = "__Host-learnops-session"
TOOL = "studio"
ROLES = frozenset({"mentor", "administrator"})
# B3 section 3.1: a positive integer in ASCII digits, no leading zero.
_CONTEXT_ID = re.compile(r"[1-9][0-9]*")
# What `secrets.token_urlsafe` produces. Anything else cannot be our cookie and is never sent on.
_COOKIE_VALUE = re.compile(r"[A-Za-z0-9_-]{1,256}")
_MAX_ANSWER_BYTES = 64 * 1024


class AccessRefused(Exception):
    """A request is not allowed or cannot be checked. `status` is the HTTP status, `code` is stable,
    and `message` says what happened and what to do (PRD UI-05)."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Principal:
    """The verified session of one request. No name and no email: Studio never needs them."""

    iss: str
    sub: str
    role: str
    context_id: str
    context_title: str | None


class SessionSource(Protocol):
    def session(self, cookie: str) -> Principal:
        """The principal for a session cookie value, or raise `AccessRefused`."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return (
            None  # a redirect is an answer we did not expect: it ends in an HTTPError
        )


class GatewaySessions:
    """Asks the LTI gateway about a session cookie over HTTP."""

    def __init__(self, base_url: str, *, timeout_seconds: float) -> None:
        self._url = f"{base_url.rstrip('/')}/lti/session?tool={TOOL}"
        self._timeout = timeout_seconds
        # An empty ProxyHandler: the cookie goes to the gateway only, never to a proxy that the
        # host's http_proxy variable names (that proxy would see the session cookie).
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirects
        )

    def session(self, cookie: str) -> Principal:
        if not _COOKIE_VALUE.fullmatch(cookie):
            raise _refused(401, "session_ended", messages.SESSION_ENDED)
        request = urllib.request.Request(  # noqa: S310 - the scheme is checked in the settings
            self._url, headers={"Cookie": f"{SESSION_COOKIE}={cookie}"}
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise _refused(503, "gateway_unavailable", messages.GATEWAY_DOWN)
                raw = response.read(_MAX_ANSWER_BYTES + 1)
        except urllib.error.HTTPError as error:
            raise _from_error(error) from None
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            http.client.HTTPException,
        ):
            # HTTPException: an answer that is not HTTP at all (a bad status line, a cut-short body).
            raise _refused(503, "gateway_unavailable", messages.GATEWAY_DOWN) from None
        return _principal(raw)


def _refused(status: int, code: str, message: str) -> AccessRefused:
    return AccessRefused(status, code, message)


def _from_error(error: urllib.error.HTTPError) -> AccessRefused:
    code = _error_code(error)
    if error.code == 401:
        return _refused(401, "session_ended", messages.SESSION_ENDED)
    if error.code == 403:
        if code == "session_wrong_tool":
            return _refused(403, "session_wrong_tool", messages.WRONG_TOOL)
        return _refused(403, "not_allowed", messages.NOT_ALLOWED)
    if error.code == 404 and code == "tool_unknown":
        return _refused(503, "gateway_not_set_up", messages.GATEWAY_NOT_SET_UP)
    return _refused(503, "gateway_unavailable", messages.GATEWAY_DOWN)


def _error_code(error: urllib.error.HTTPError) -> str | None:
    try:
        body = json.loads(error.read(_MAX_ANSWER_BYTES))
    except (ValueError, OSError, http.client.HTTPException, RecursionError):
        return None
    value = body.get("error") if isinstance(body, dict) else None
    return value if isinstance(value, str) else None


def _principal(raw: bytes) -> Principal:
    """The B3 launch result inside the gateway's answer, checked again here."""
    try:
        if len(raw) > _MAX_ANSWER_BYTES:
            raise ValueError("too long")
        body = json.loads(raw)
        launch = body["launch"]
        context = launch["context"]
        if body["tool"] != TOOL:
            raise ValueError("another tool")
        iss, sub, role = launch["iss"], launch["sub"], launch["role"]
        context_id, title = context["id"], context.get("title")
        if not all(isinstance(v, str) and v for v in (iss, sub, role, context_id)):
            raise ValueError("a field is not text")
        if title is not None and not isinstance(title, str):
            raise ValueError("the title is not text")
        if not _CONTEXT_ID.fullmatch(context_id):
            raise ValueError("the context id is not a course id")
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # RecursionError: JSON nested thousands deep, which fits in the size limit.
        raise _refused(503, "gateway_bad_answer", messages.GATEWAY_BAD_ANSWER) from None
    if role not in ROLES:
        if (
            role == "learner"
        ):  # the gateway refuses it first; this is the second check (EXT-07)
            raise _refused(403, "not_allowed", messages.NOT_ALLOWED)
        raise _refused(503, "gateway_bad_answer", messages.GATEWAY_BAD_ANSWER)
    return Principal(iss, sub, role, context_id, title)

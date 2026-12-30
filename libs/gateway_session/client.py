"""Who is asking: the LTI session of the gateway, read by a tool behind it (PRD SEC-02).

A tool does no LTI itself (SEC-01). The gateway in `libs/lti/gateway` verifies the launch, keeps the
server-side session and sets the session cookie; a tool only asks it
`GET /lti/session?tool=<its name>` with that cookie and trusts nothing it cannot check again: the
answer must be a B3 launch result for that tool, with a mentor or administrator role.

The user-facing text stays with each tool (one place per module): `messages` maps every code in
`MESSAGE_CODES` to the tool's own sentence.
"""

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

# The cookie the gateway sets (ADR 0001 section 8.2). The browser sends it to Studio because both
# are served from the one host behind the reverse proxy.
SESSION_COOKIE = "__Host-learnops-session"
# Every code an `AccessRefused` of this module can carry.
MESSAGE_CODES = (
    "session_ended",
    "session_wrong_tool",
    "not_allowed",
    "gateway_not_set_up",
    "gateway_unavailable",
    "gateway_bad_answer",
)
ROLES = frozenset({"mentor", "administrator"})
# B3 section 3.1: a positive integer in ASCII digits, no leading zero.
_CONTEXT_ID = re.compile(r"[1-9][0-9]*")
# What `secrets.token_urlsafe` produces. Anything else cannot be our cookie and is never sent on.
_COOKIE_VALUE = re.compile(r"[A-Za-z0-9_-]{1,256}")
# The CSRF token the gateway derives from the session (`lti.gateway.csrf.csrf_token`): the
# hexadecimal form of a SHA-256 digest. [0-9a-f], not \d, so no other script's digits pass.
_CSRF_TOKEN = re.compile(r"[0-9a-f]{64}")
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
    """The verified session of one request. No name and no email: the tools never need them."""

    iss: str
    sub: str
    role: str
    context_id: str
    context_title: str | None
    # The token a route that changes something checks with `lti.gateway.csrf.csrf_ok` (SEC-09).
    # None when the gateway's answer carries none (an older gateway). `csrf_ok` refuses an empty
    # expected token, so a route passes `principal.csrf_token or ""` and a missing token never
    # lets a request through. A SECRET for as long as the session lives: never log it. It is left
    # out of `repr`, so printing the principal does not print it.
    csrf_token: str | None = field(default=None, repr=False)
    # The placement the launch came from (B3 `resource_link.id`), for a tool that keeps a choice per
    # placement. None when the answer carries none; a tool that needs it says so itself.
    resource_link_id: str | None = None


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

    def __init__(
        self,
        base_url: str,
        *,
        tool: str,
        messages: Mapping[str, str],
        timeout_seconds: float,
    ) -> None:
        # A missing sentence must fail at start-up, not on the first refused request.
        self._messages = {code: messages[code] for code in MESSAGE_CODES}
        self._tool = tool
        query = urllib.parse.urlencode(
            {"tool": tool}
        )  # never more than the one parameter
        self._url = f"{base_url.rstrip('/')}/lti/session?{query}"
        self._timeout = timeout_seconds
        # An empty ProxyHandler: the cookie goes to the gateway only, never to a proxy that the
        # host's http_proxy variable names (that proxy would see the session cookie).
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirects
        )

    def session(self, cookie: str) -> Principal:
        if not _COOKIE_VALUE.fullmatch(cookie):
            raise self._refused(401, "session_ended")
        request = urllib.request.Request(  # noqa: S310 - the scheme is checked in the settings
            self._url, headers={"Cookie": f"{SESSION_COOKIE}={cookie}"}
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise self._refused(503, "gateway_unavailable")
                raw = response.read(_MAX_ANSWER_BYTES + 1)
        except urllib.error.HTTPError as error:
            raise self._from_error(error) from None
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            http.client.HTTPException,
        ):
            # HTTPException: an answer that is not HTTP at all (a bad status line, a cut-short body).
            raise self._refused(503, "gateway_unavailable") from None
        return self._principal(raw)

    def _refused(self, status: int, code: str) -> AccessRefused:
        return AccessRefused(status, code, self._messages[code])

    def _from_error(self, error: urllib.error.HTTPError) -> AccessRefused:
        code = _error_code(error)
        if error.code == 401:
            return self._refused(401, "session_ended")
        if error.code == 403:
            if code == "session_wrong_tool":
                return self._refused(403, "session_wrong_tool")
            return self._refused(403, "not_allowed")
        if error.code == 404 and code == "tool_unknown":
            return self._refused(503, "gateway_not_set_up")
        return self._refused(503, "gateway_unavailable")

    def _principal(self, raw: bytes) -> Principal:
        """The B3 launch result inside the gateway's answer, checked again here."""
        try:
            if len(raw) > _MAX_ANSWER_BYTES:
                raise ValueError("too long")
            body = json.loads(raw)
            launch = body["launch"]
            context = launch["context"]
            if body["tool"] != self._tool:
                raise ValueError("another tool")
            iss, sub, role = launch["iss"], launch["sub"], launch["role"]
            context_id, title = context["id"], context.get("title")
            if not all(isinstance(v, str) and v for v in (iss, sub, role, context_id)):
                raise ValueError("a field is not text")
            if title is not None and not isinstance(title, str):
                raise ValueError("the title is not text")
            if not _CONTEXT_ID.fullmatch(context_id):
                raise ValueError("the context id is not a course id")
            # Absent is an older gateway; present must be a token, so a garbled one is not kept.
            csrf = body["csrf_token"] if "csrf_token" in body else None
            if "csrf_token" in body and not (
                isinstance(csrf, str) and _CSRF_TOKEN.fullmatch(csrf)
            ):
                raise ValueError("the csrf token is not a token")
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            # RecursionError: JSON nested thousands deep, which fits in the size limit.
            raise self._refused(503, "gateway_bad_answer") from None
        link = launch.get("resource_link")
        link_id = link.get("id") if isinstance(link, dict) else None
        if not isinstance(link_id, str) or not link_id:
            link_id = None
        if role not in ROLES:
            if (
                role == "learner"
            ):  # the gateway refuses it first; this is the second check (EXT-07)
                raise self._refused(403, "not_allowed")
            raise self._refused(503, "gateway_bad_answer")
        return Principal(iss, sub, role, context_id, title, csrf, link_id)


def _error_code(error: urllib.error.HTTPError) -> str | None:
    try:
        body = json.loads(error.read(_MAX_ANSWER_BYTES))
    except (ValueError, OSError, http.client.HTTPException, RecursionError):
        return None
    value = body.get("error") if isinstance(body, dict) else None
    return value if isinstance(value, str) else None

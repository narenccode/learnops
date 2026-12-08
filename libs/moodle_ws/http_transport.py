"""A real transport: Moodle's REST web-service protocol over HTTP(S), standard library only.

Endpoint `<site url>/webservice/rest/server.php`, one POST per call, form-encoded, with `wstoken`,
`wsfunction` and `moodlewsrestformat=json`. The token goes in the request body, never in the URL.
No redirect is followed and no proxy is read from the environment: either could hand the token to
another server. Certificate checking is Python's default and there is no option to turn it off.

Reads were tried once on the Moodle 5.3 lab (README). Of the error codes below only invalidtoken
was observed; the others are read from Moodle's source: NOT VERIFIED. An unknown error answer fails
closed as UnexpectedResponse.

Grade writes are refused: this library does not yet enforce B4 R16 to R18, and without R16 a write
could replace a mentor's own unreleased grade.

This is the only module that sends the token. The client replaces every error message with a fixed
one, and the messages raised here never hold the token, the URL or a parameter.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from email.message import Message
from typing import IO, Any, Final, Protocol
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import (
    BaseHandler,
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from . import messages
from .client import SAVE_GRADE, is_file_path
from .config import SiteSettings
from .errors import (
    FileNotFound,
    GradeWriteNotAllowed,
    MoodleConfigError,
    MoodleError,
    NotSupported,
    PermissionDenied,
    TokenInvalid,
    UnexpectedResponse,
)

ENDPOINT: Final = "/webservice/rest/server.php"
TIMEOUT_VARIABLE: Final = "MOODLE_WS_TIMEOUT_S"
DEADLINE_VARIABLE: Final = "MOODLE_WS_DEADLINE_S"
MAX_BYTES_VARIABLE: Final = "MOODLE_WS_MAX_RESPONSE_BYTES"
_CHUNK_BYTES: Final = 64 * 1024

_NOT_JSON: Final = object()

# Moodle's errorcode values (from the Moodle source; only invalidtoken seen on a site).
_ERROR_CLASSES: Final[Mapping[str, type[MoodleError]]] = {
    "invalidtoken": TokenInvalid,
    "accessexception": PermissionDenied,
    "nopermissions": PermissionDenied,
    "requireloginerror": PermissionDenied,
    "webservicesnotenabled": NotSupported,
    "servicenotavailable": NotSupported,
}


@dataclass(frozen=True)
class TransportLimits:
    """Local safety limits, not Moodle rules.

    timeout_s bounds each blocking socket operation (urllib has no other kind); deadline_s is the
    overall deadline, checked only between the pieces of the answer."""

    timeout_s: float = 30.0
    deadline_s: float = 120.0
    max_response_bytes: int = 10 * 1024 * 1024


def _positive(
    environ: Mapping[str, str], variable: str, default: float, whole: bool = False
) -> float:
    text = environ.get(variable, "").strip()
    if not text:
        return default
    try:
        number: float = int(text) if whole else float(text)
    except ValueError:
        number = 0
    if not (math.isfinite(number) and number > 0):
        raise MoodleConfigError(messages.INVALID_LIMIT.format(variable=variable))
    return number


def load_limits(environ: Mapping[str, str] | None = None) -> TransportLimits:
    source = os.environ if environ is None else environ
    default = TransportLimits()
    return TransportLimits(
        timeout_s=_positive(source, TIMEOUT_VARIABLE, default.timeout_s),
        deadline_s=_positive(source, DEADLINE_VARIABLE, default.deadline_s),
        max_response_bytes=int(
            _positive(source, MAX_BYTES_VARIABLE, default.max_response_bytes, True)
        ),
    )


class _Response(Protocol):
    def read1(self, amt: int = ..., /) -> bytes: ...

    def __enter__(self) -> _Response: ...

    def __exit__(self, *args: object) -> object: ...


Opener = Callable[[Request, float], _Response]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> None:
        return None  # urllib then reports the 3xx answer as an HTTPError


def build_moodle_opener(*handlers: BaseHandler) -> Opener:
    """urllib without redirects or proxies. Tests pass a handler that stands in for the network."""
    # An empty ProxyHandler replaces the default one, which reads *_proxy from the environment.
    director = build_opener(ProxyHandler({}), _NoRedirect(), *handlers)

    def send(request: Request, timeout: float) -> _Response:
        response: _Response = director.open(request, timeout=timeout)
        return response

    return send


def _flatten(prefix: str, value: Any) -> Iterator[tuple[str, str]]:
    """Moodle's array form. The client has already copied the parameters into plain values."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield from _flatten(f"{prefix}[{key}]", item)
    elif isinstance(value, list | tuple):
        for index, item in enumerate(value):
            yield from _flatten(f"{prefix}[{index}]", item)
    elif isinstance(value, bool):
        yield prefix, "1" if value else "0"
    elif value is None:
        return
    elif isinstance(value, str | int | float):
        yield prefix, str(value)
    else:  # sets have no order Moodle could rely on
        raise UnexpectedResponse(messages.TRANSPORT_PARAMETER_REFUSED)


def encode_params(params: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The form fields for these parameters, in a stable order. No token here."""
    fields: list[tuple[str, str]] = []
    for name, value in params.items():
        fields.extend(_flatten(str(name), value))
    return fields


def endpoint(settings: SiteSettings) -> str:
    return settings.url.rstrip("/") + ENDPOINT


def _error_for(answer: Any, settings: SiteSettings) -> MoodleError | None:
    """Moodle answers a failed call with HTTP 200 and an object holding `exception`."""
    if not isinstance(answer, dict) or "exception" not in answer:
        return None
    kind = _ERROR_CLASSES.get(str(answer.get("errorcode", "")), UnexpectedResponse)
    return kind(messages.UNEXPECTED.format(site=settings.site))


class HttpTransport:
    """MoodleTransport over Moodle's REST protocol. It never retries (B4 R11).

    Pass `opener` and `clock` in tests. Without `limits`, they are read from the environment."""

    # Remove, with the check in call(), only together with B4 R16 to R18.
    refuses_grade_writes: Final = True

    def __init__(
        self,
        opener: Opener | None = None,
        limits: TransportLimits | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._opener = build_moodle_opener() if opener is None else opener
        self._limits = load_limits() if limits is None else limits
        self._clock = clock

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        if (
            function == SAVE_GRADE
        ):  # also covers a wrapper that hides the attribute above
            raise GradeWriteNotAllowed(messages.GRADE_WRITES_NOT_ENABLED)
        fields = [
            ("wstoken", settings.token.reveal()),
            ("wsfunction", function),
            ("moodlewsrestformat", "json"),
            *encode_params(params),
        ]
        request = Request(
            endpoint(settings),
            data=urlencode(fields).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        raw = self._exchange(request, settings)
        try:
            answer = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            answer = _NOT_JSON
        if answer is _NOT_JSON:
            raise _unexpected(settings)
        error = _error_for(answer, settings)
        if error is not None:
            raise error
        return answer

    def download(self, settings: SiteSettings, path: str, max_bytes: int) -> bytes:
        """One GET of a submitted file, with the token in the site's own file address (B4 §2,
        lab check 10). The address is never raised or logged: an HTTP status becomes its own
        error (404 FileNotFound, 401 and 403 PermissionDenied, another 4xx UnexpectedResponse),
        any other failure a ConnectionError, none of them holding the address. A JSON answer with
        `exception` or `errorcode` is Moodle's error, never the file: on the 5.3 lab (8 Dec 2026)
        a download the service may not make came back as HTTP 200 with
        {"error": ..., "errorcode": "accessexception"}. The service needs "Can download files"."""
        if not is_file_path(path):
            raise _unexpected(settings)
        query = urlencode([("token", settings.token.reveal())])
        request = Request(f"{settings.url.rstrip('/')}/{path}?{query}", method="GET")
        failure: Exception | None = None
        raw = b""
        try:
            raw = self._exchange(request, settings, max_bytes)
        except HTTPError as error:  # holds the address; only its status is kept
            failure = _status_error(error.code, settings)
        except (OSError, http.client.HTTPException):
            # URLError and TimeoutError may hold the address; IncompleteRead and BadStatusLine
            # (a cut-off or garbled answer) are not OSError but are network failures too.
            failure = ConnectionError("the file could not be downloaded")
        if failure is not None:
            raise failure  # outside the except block, so the original is not kept
        refusal = _download_error(raw, settings)
        if refusal is not None:
            raise refusal
        return raw

    def _exchange(
        self, request: Request, settings: SiteSettings, max_bytes: int | None = None
    ) -> bytes:
        """Send once and read the answer. OSError (network, timeout, HTTP status) passes up: the
        client turns it into MoodleUnreachable with a fixed message."""
        limits = self._limits
        deadline = self._clock() + limits.deadline_s
        try:
            timeout = min(limits.timeout_s, limits.deadline_s)
            with self._opener(request, timeout) as response:
                return self._read(response, deadline, settings, max_bytes)
        except HTTPError as error:
            error.close()  # it still holds the open response
            if not 300 <= error.code < 400:
                raise
        # Only a refused redirect reaches here. Raised outside the except block so the HTTPError,
        # which holds the address, is dropped.
        raise _unexpected(settings)

    def _read(
        self,
        response: _Response,
        deadline: float,
        settings: SiteSettings,
        max_bytes: int | None = None,
    ) -> bytes:
        """read1 returns as soon as some bytes arrive, so a slow trickle cannot hide inside one
        read and outlast the deadline. An answer that ends before its Content-Length is a
        network failure (http.client leaves `length` above 0 and raises nothing): a cut-off file
        must never be returned as the whole one (review on #322)."""
        body = bytearray()
        while True:
            if self._clock() > deadline:
                raise TimeoutError("the overall deadline of the call passed")
            piece = response.read1(_CHUNK_BYTES)
            if not piece:
                missing = getattr(response, "length", None)
                if type(missing) is int and missing > 0:
                    raise ConnectionError("the answer ended before its declared length")
                return bytes(body)
            body += piece
            limit = self._limits.max_response_bytes if max_bytes is None else max_bytes
            if len(body) > limit:
                raise _unexpected(settings)


def _status_error(status: int, settings: SiteSettings) -> Exception:
    text = messages.UNEXPECTED.format(site=settings.site)
    if status == 404:
        return FileNotFound(text)
    if status in (401, 403):
        return PermissionDenied(text)
    if 400 <= status < 500:
        return UnexpectedResponse(text)
    return ConnectionError("the file could not be downloaded")


def _download_error(raw: bytes, settings: SiteSettings) -> MoodleError | None:
    """Moodle's error, if the answer is a JSON object holding `exception` or `errorcode`."""
    if raw.lstrip()[:1] != b"{":
        return None
    try:
        answer = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(answer, dict) or not (
        "exception" in answer or "errorcode" in answer
    ):
        return None
    kind = _ERROR_CLASSES.get(str(answer.get("errorcode", "")), UnexpectedResponse)
    return kind(messages.UNEXPECTED.format(site=settings.site))


def _unexpected(settings: SiteSettings) -> UnexpectedResponse:
    return UnexpectedResponse(messages.UNEXPECTED.format(site=settings.site))

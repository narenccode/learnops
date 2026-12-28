"""The HTTP side of the smoke test: standard-library requests to the service behind its proxy."""

from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


class NetworkError(Exception):
    """The service could not be reached. The text is never shown (it can hold an address)."""


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes


class Client(Protocol):
    def request(self, method: str, path: str, headers: dict[str, str]) -> Response: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None  # a redirect is an answer, not something to follow (it could leave the service)


class UrllibClient:
    """Sends every request to `base` and nowhere else: `path` is joined to it, never replaced."""

    def __init__(self, base: str, timeout: float = 30.0) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def request(self, method: str, path: str, headers: dict[str, str]) -> Response:
        if not path.startswith("/"):
            raise NetworkError("path")
        call = urllib.request.Request(  # noqa: S310 - settings allow only http(s)
            self.base + path,
            data=b"" if method == "POST" else None,
            headers=headers,
            method=method,
        )
        try:
            with self._opener.open(call, timeout=self.timeout) as answer:  # noqa: S310
                return Response(answer.status, answer.read())
        except urllib.error.HTTPError as error:
            return Response(error.code, _read(error))
        except (urllib.error.URLError, OSError, ValueError):
            raise NetworkError("unreachable") from None


def _read(error: urllib.error.HTTPError) -> bytes:
    try:
        return error.read()
    except (OSError, ValueError):
        return b""

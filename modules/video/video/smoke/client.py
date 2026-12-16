"""The HTTP side of the smoke test: plain standard-library requests to the service behind its proxy."""

import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


class NetworkError(Exception):
    """The service could not be reached. The text is never shown (it can hold an address)."""


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]  # names in lower case
    body: bytes


class Client(Protocol):
    def request(
        self,
        method: str,
        path: str,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> Response: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None  # a redirect is an answer, not something to follow (it could leave the service)


class UrllibClient:
    """Sends every request to `base` and nowhere else: `path` is joined to it, never replaced."""

    def __init__(self, base: str, timeout: float = 60.0) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def request(
        self,
        method: str,
        path: str,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> Response:
        if not path.startswith("/"):
            raise NetworkError("path")
        call = urllib.request.Request(  # noqa: S310 - the address is checked to be http or https in settings
            self.base + path,
            data=body if method != "GET" else None,
            headers=headers or {},
            method=method,
        )
        try:
            with self._opener.open(call, timeout=self.timeout) as answer:  # noqa: S310
                return Response(
                    answer.status, _lower(answer.headers.items()), answer.read()
                )
        except urllib.error.HTTPError as error:
            return Response(error.code, _lower(error.headers.items()), error.read())
        except (urllib.error.URLError, OSError, ValueError):
            raise NetworkError("unreachable") from None


def _lower(items: object) -> dict[str, str]:
    return {k.lower(): v for k, v in items}  # type: ignore[attr-defined]

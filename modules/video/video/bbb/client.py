"""The two calls the intake makes to BigBlueButton's public API: getRecordings and the video download.

The shared secret is only used to sign the request; it is never logged or put in an error.
"""

from __future__ import annotations

import hashlib
import http.client
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TIMEOUT_SECONDS = 30.0
MAX_ANSWER_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 4 * 1024**3
CHUNK = 1024 * 1024
# The owner's choice (4 hours): one slow server must not hold the poll for ever.
MAX_DOWNLOAD_SECONDS = 4 * 3600


class BbbError(Exception):
    """BigBlueButton could not be read. The message holds no address and no secret."""


@dataclass(frozen=True)
class Recording:
    record_id: str
    name: str
    video_url: str | None
    metadata: dict[str, str] = field(default_factory=dict)


class _SameServer(urllib.request.HTTPRedirectHandler):
    """A redirect to another server is refused: a recording's address must not reach elsewhere."""

    def __init__(self, allowed: Callable[[str], bool]) -> None:
        self._allowed = allowed

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Any:
        if not self._allowed(newurl):
            raise BbbError("redirect to another server")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    def __init__(self, base_url: str, secret: str, opener: Any = None) -> None:
        self._base = base_url.rstrip("/") + "/"
        self._secret = secret
        self._opener = opener or urllib.request.build_opener(
            _SameServer(self.on_server)
        )

    def on_server(self, url: str) -> bool:
        ours, theirs = urllib.parse.urlsplit(self._base), urllib.parse.urlsplit(url)
        return (theirs.scheme, theirs.netloc) == (ours.scheme, ours.netloc)

    def _signed(self, call: str, query: str) -> str:
        checksum = hashlib.sha256(f"{call}{query}{self._secret}".encode()).hexdigest()
        joined = f"{query}&checksum={checksum}" if query else f"checksum={checksum}"
        return f"{self._base}api/{call}?{joined}"

    def recordings(self) -> list[Recording]:
        try:
            with self._opener.open(
                self._signed("getRecordings", ""), timeout=TIMEOUT_SECONDS
            ) as got:
                body = got.read(MAX_ANSWER_BYTES + 1)
        except (
            OSError
        ):  # URLError and HTTPError too; their text holds the signed address
            raise BbbError("request failed") from None
        return parse(body)

    def download(self, url: str, destination: Path) -> None:
        if not self.on_server(url):
            raise BbbError("address on another server")
        size = 0
        started = time.monotonic()
        try:
            with self._opener.open(
                url, timeout=TIMEOUT_SECONDS
            ) as got, destination.open("wb") as out:
                declared = _declared_length(got)
                while chunk := got.read(CHUNK):
                    size += len(chunk)
                    if size > MAX_VIDEO_BYTES:
                        raise BbbError("video too large")
                    if time.monotonic() - started > MAX_DOWNLOAD_SECONDS:
                        raise BbbError("download too slow")
                    out.write(chunk)
        except (OSError, http.client.HTTPException):
            # IncompleteRead (a chunked answer cut short) is an HTTPException, not an OSError.
            raise BbbError("download failed") from None
        if size == 0:
            raise BbbError("empty video")
        # read(CHUNK) returns b"" without an error when the server closes early.
        if declared is not None and size != declared:
            raise BbbError("video cut short")


def _declared_length(response: Any) -> int | None:
    """The Content-Length the server announced, or None when there is none or it is not a number."""
    value = getattr(response, "headers", {}).get("Content-Length")
    return (
        int(value)
        if value is not None and str(value).isascii() and str(value).isdigit()
        else None
    )


def parse(body: bytes) -> list[Recording]:
    # A DOCTYPE is how XML entity attacks start, and the API's answers never have one.
    if len(body) > MAX_ANSWER_BYTES or b"<!DOCTYPE" in body:
        raise BbbError("answer refused")
    try:
        root = ElementTree.fromstring(body)  # noqa: S314 - DOCTYPE refused above
    except ElementTree.ParseError:
        raise BbbError("answer is not XML") from None
    if root.findtext("returncode") != "SUCCESS":
        raise BbbError("call refused")
    found = []
    for item in root.iterfind("recordings/recording"):
        record_id = (item.findtext("recordID") or "").strip()
        if not record_id:
            continue
        video = None
        if item.findtext("published") == "true":
            for form in item.iterfind("playback/format"):
                if form.findtext("type") == "video":
                    video = (form.findtext("url") or "").strip() or None
        metadata = {m.tag: (m.text or "").strip() for m in item.iterfind("metadata/*")}
        found.append(
            Recording(record_id, (item.findtext("name") or "").strip(), video, metadata)
        )
    return found

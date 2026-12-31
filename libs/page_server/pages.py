"""The built pages, served with security headers (PRD SEC-05).

Every response carries `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and a
Content-Security-Policy that allows only the service's own scripts and styles, and images and media
from one media server when the module names one. The page `index.html` is never cached, so a new
build shows at once; the hashed files under `assets/` are cached for a year.

`frame-ancestors` is `'self'` plus the sites a module lists: with none, Moodle cannot show the pages
inside a frame (the guide's decision on issue 112, 17 December 2026: the supported launch is a new
window).
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

_SOURCE = re.compile(r"^https://[A-Za-z0-9.-]+(:\d{1,5})?$")


def https_origin(address: str) -> str | None:
    """`https://host[:port]` of an https address, or None when it is not one.

    Only the origin is kept: a path, query or fragment is dropped, so a media base address such as
    `https://media.example.test/files/` gives `https://media.example.test`. A user name or password,
    a port outside 1 to 65535, or a host with other characters makes the whole address refused."""
    try:
        parts = urlsplit(address.strip())
        hostname = parts.hostname
        port = parts.port  # ValueError above 65535 or when not a number
    except (
        ValueError
    ):  # a broken address, such as an unclosed IPv6 bracket: not a source
        return None
    if parts.scheme != "https" or not hostname or parts.username or parts.password:
        return None
    if port is not None and not 1 <= port <= 65535:
        return None
    origin = f"https://{parts.netloc}"
    return origin if _SOURCE.match(origin) else None


def frame_ancestors(sites: str) -> str:
    """`'self'` and every https origin in `sites` (separated by spaces); anything else is dropped."""
    allowed = [
        origin for word in sites.split() if (origin := https_origin(word)) is not None
    ]
    return " ".join(["'self'", *allowed])


def content_security_policy(
    *, media_base_url: str = "", frame_sites: str = "", framed_hosts: str = ""
) -> str:
    """`framed_hosts`: host names, separated by spaces, that a page may show in a frame. Without any,
    there is no `frame-src` and `default-src` applies."""
    framed = [o for h in framed_hosts.split() if (o := https_origin(f"https://{h}"))]
    media = https_origin(media_base_url)
    media_source = f" {media}" if media else ""
    return "; ".join(
        [
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            f"img-src 'self'{media_source}",
            f"media-src 'self'{media_source}",
            "connect-src 'self'",
            *([f"frame-src {' '.join(framed)}"] if framed else []),
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            f"frame-ancestors {frame_ancestors(frame_sites)}",
        ]
    )


class Pages(StaticFiles):
    """A folder of built pages, mounted with `app.mount(prefix, Pages(...))`."""

    def __init__(self, *, directory: str, policy: str) -> None:
        super().__init__(directory=directory, html=True)
        self._policy = policy

    def file_response(
        self, full_path: Any, stat_result: Any, scope: Scope, status_code: int = 200
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        hashed = "/assets/" in str(scope.get("path", ""))
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if hashed else "no-cache"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = self._policy
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

"""The built pages, served with security headers (PRD SEC-05; design section 9).

Every response carries `X-Content-Type-Options: nosniff` and a Content-Security-Policy that allows only this
service's own scripts and styles, and media from the media server (`MEDIA_BASE_URL`) only. The page `index.html`
is never cached, so a new build shows at once; the hashed files under `assets/` are cached for a year.

`frame-ancestors` says which sites may show the pages inside a frame. The default is `'self'`: Moodle cannot
embed them. The guide decided (issue 112, 17 December 2026) that the supported launch is a new window, so the
default stays; `VIDEO_FRAME_ANCESTORS` (sites separated by spaces, each an https address) is only for a later
decision to embed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

_SOURCE = re.compile(r"^https://[A-Za-z0-9.-]+(:\d{1,5})?$")


def _origin(address: str) -> str | None:
    """`https://host[:port]` of an address, or None when it is not a plain https address."""
    parts = urlsplit(address.strip())
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        return None
    origin = f"https://{parts.netloc}"
    return origin if _SOURCE.match(origin) else None


def frame_ancestors(env: Mapping[str, str]) -> str:
    sites = [
        origin
        for word in env.get("VIDEO_FRAME_ANCESTORS", "").split()
        if (origin := _origin(word)) is not None
    ]
    return " ".join(["'self'", *sites])


def content_security_policy(env: Mapping[str, str]) -> str:
    media = _origin(env.get("MEDIA_BASE_URL", ""))
    media_source = f" {media}" if media else ""
    return "; ".join(
        [
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            f"img-src 'self'{media_source}",
            f"media-src 'self'{media_source}",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            f"frame-ancestors {frame_ancestors(env)}",
        ]
    )


class Pages(StaticFiles):
    def __init__(self, *, directory: str, env: Mapping[str, str]) -> None:
        super().__init__(directory=directory, html=True)
        self._policy = content_security_policy(env)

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

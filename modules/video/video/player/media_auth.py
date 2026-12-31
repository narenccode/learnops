"""`GET /media-auth` (FR-X-11, design 3.3): the media proxy asks it before serving an `hmac`-signed
address. The signature is the authorisation, so no session is read. Added only with the player on and
MEDIA_SIGNING=hmac; it protects only the addresses the proxy is set up to check."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final
from urllib.parse import parse_qs, unquote, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import Response

from media_paths.signing import HmacSigner

NO_STORE = {"Cache-Control": "no-store"}
DEFAULT_TTL_S: Final = 3600
MIN_TTL_S: Final = 60
MAX_TTL_S: Final = 7 * 24 * 3600


def url_ttl(env: Mapping[str, str]) -> int:
    """MEDIA_URL_TTL_S: how long a media address lasts, in seconds."""
    raw = env.get("MEDIA_URL_TTL_S", "").strip()
    if not raw:
        return DEFAULT_TTL_S
    if not (raw.isascii() and raw.isdigit() and MIN_TTL_S <= int(raw[:9]) <= MAX_TTL_S):
        raise ValueError(
            f"MEDIA_URL_TTL_S must be a whole number from {MIN_TTL_S} to {MAX_TTL_S}."
        )
    return int(raw)


def allowed(signer: HmacSigner, original_uri: str) -> bool:
    """Whether the address the browser asked the proxy for carries a good signature."""
    asked = urlsplit(original_uri)
    base = urlsplit(signer.media_base_url).path + "/"
    if not asked.path.startswith(base):
        return False
    query = parse_qs(asked.query)
    expires = query.get(signer.expires_param, [])
    signature = query.get(signer.signature_param, [])
    if len(expires) != 1 or len(signature) != 1:
        return False
    # Decoded once, as it was encoded; `verify` refuses a path with "..", "%" and the like.
    path = unquote(asked.path.removeprefix(base))
    return signer.verify(path, expires[0], signature[0])


def add_media_auth(app: FastAPI, signer: HmacSigner) -> None:
    @app.get("/media-auth")
    def check(request: Request) -> Response:
        ok = allowed(signer, request.headers.get("X-Original-URI", ""))
        # 403, not 404: nginx's `auth_request` accepts only 2xx, 401 and 403.
        return Response(status_code=204 if ok else 403, headers=NO_STORE)

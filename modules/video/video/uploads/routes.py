"""`GET /uploads-auth`: the check the reverse proxy makes before **every** request under `/uploads/`.

The proxy sends the original method in `X-Original-Method` and the original path in `X-Original-URI`
(README has an nginx example; behind a path prefix the address starts with the prefix, `VIDEO_ROOT_PATH`); the browser's cookie, `Origin`, CSRF header and `Upload-Metadata` come
along unchanged. 204 lets the request through to `tusd`. Resuming, looking at or stopping an upload
that is not the caller's is a 403, the same as for one that does not exist, so no one learns it exists
(SEC-02, design section 5). It is 403 and not 404 because nginx's `auth_request` accepts only 2xx, 401 and 403
from the check: any other status is a 500 for the client.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from gateway_session import AccessRefused, SessionSource

from video.uploads import access, hooks
from video.uploads import messages as upload_messages
from video.uploads.repository import Uploads

NO_STORE: Final = {"Cache-Control": "no-store"}
CHANGING: Final = ("POST", "PATCH", "DELETE")
TUS_ID: Final = re.compile(r"^[0-9a-f]{32}$")
PREFIX: Final = "/uploads/"


def _answer(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status, headers=NO_STORE)


def add_upload_auth(
    app: FastAPI, sessions: SessionSource, uploads: Uploads, base_url: str
) -> None:
    @app.get("/uploads-auth")
    def check(request: Request) -> Response:
        carried = {"Header": {name: [value] for name, value in request.headers.items()}}
        try:
            who = hooks.principal(sessions, carried)
        except AccessRefused as refused:
            return _answer(refused.status, refused.code, refused.message)
        request.state.principal = who
        method = request.headers.get("X-Original-Method", "").upper()
        if method == "OPTIONS" or method not in ("HEAD", *CHANGING):
            return _answer(403, "not_allowed", upload_messages.NOT_FROM_THE_PAGE)
        if method in CHANGING and not hooks.from_the_page(base_url, carried):
            return _answer(403, "not_from_the_page", upload_messages.NOT_FROM_THE_PAGE)
        if method == "POST":
            meta = hooks.parse_metadata(request.headers.get("Upload-Metadata"))
            allowed = access.may_create(who, uploads.lesson(meta.get("lesson", "")))
            refusal = _answer(403, "lesson_not_found", upload_messages.NO_LESSON)
        else:
            path = urlsplit(request.headers.get("X-Original-URI", "")).path
            # Behind a proxy that serves Video under a prefix (VIDEO_ROOT_PATH, e.g. /video) the proxy sends
            # the browser's own address, so the prefix is part of what is stripped.
            prefix = request.scope.get("root_path", "").rstrip("/") + PREFIX
            tus_id = path.removeprefix(prefix).strip("/")
            allowed = bool(TUS_ID.match(tus_id)) and access.may_use(
                who, uploads.by_tus(tus_id)
            )
            refusal = _answer(403, "upload_not_found", upload_messages.NOT_FOUND)
        return Response(status_code=204, headers=NO_STORE) if allowed else refusal

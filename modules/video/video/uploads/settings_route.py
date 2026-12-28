"""`GET /upload-settings`: the part size the page must send (FR-V-01: chunk size configurable).

The browser cuts the file into parts, so it has to learn the configured size from the service. A part must
stay below the proxy's request limit, which `UPLOAD_CHUNK_MB` is checked against at start. Any signed-in
session may ask: it holds no data about a lesson or a person.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from gateway_session import SESSION_COOKIE, AccessRefused, SessionSource

from video import messages
from video.uploads.checks import UploadLimits

NO_STORE = {"Cache-Control": "no-store"}


def add_upload_settings_route(
    app: FastAPI, sessions: SessionSource, limits: UploadLimits
) -> None:
    @app.get("/upload-settings")
    def upload_settings(request: Request) -> JSONResponse:
        cookie = request.cookies.get(SESSION_COOKIE)
        try:
            if not cookie:
                raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
            request.state.principal = sessions.session(cookie)
        except AccessRefused as refused:
            return JSONResponse(
                {"error": refused.code, "message": refused.message},
                refused.status,
                headers=NO_STORE,
            )
        return JSONResponse(
            {"chunk_bytes": limits.chunk_bytes, "max_bytes": limits.max_bytes},
            headers=NO_STORE,
        )

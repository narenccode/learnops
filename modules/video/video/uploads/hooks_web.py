"""The tusd hook service: `POST /hooks` (design section 5). Run as its own container, never published.

`uvicorn video.uploads.hooks_web:create_app --factory`. It needs the same settings as the web service
(VIDEO_LTI_GATEWAY_URL, GATEWAY_BASE_URL, VIDEO_DATABASE_URL) and the media settings (MEDIA_*), because
a finished file is checked and moved in the media store.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from video.health import Health, health_payload
from video.uploads import hooks
from video.uploads.checks import SettingError, UploadLimits

SERVICE_NAME = "video-upload-hooks"
WEB = ("http://", "https://")


def create_app(built: hooks.Hooks | None = None) -> FastAPI:
    """`built` is for tests; the service builds it from the environment."""
    app = FastAPI(
        title="LearnOps Video upload hooks",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    parts = built or _from_env(os.environ)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return health_payload(SERVICE_NAME)

    @app.post("/hooks")
    async def hook(request: Request) -> Any:
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"error": "bad_request"}, 400)
        if not isinstance(payload, dict):
            return JSONResponse({"error": "bad_request"}, 400)
        return JSONResponse(hooks.handle(parts, payload))

    return app


def _from_env(env: Mapping[str, str]) -> hooks.Hooks:
    gateway = env.get("VIDEO_LTI_GATEWAY_URL", "").strip()
    public = env.get("GATEWAY_BASE_URL", "").strip()
    database = env.get("VIDEO_DATABASE_URL", "").strip()
    if not (gateway.startswith(WEB) and public.startswith(WEB) and database):
        sys.exit(
            "Set VIDEO_LTI_GATEWAY_URL, GATEWAY_BASE_URL and VIDEO_DATABASE_URL, then start the hook service again."
        )
    import psycopg
    from gateway_session import GatewaySessions

    from media_storage.config import StorageSettings, create_store
    from video.status.routes import SESSION_MESSAGES
    from video.uploads.repository import PostgresUploads

    try:
        limits = UploadLimits.from_env(env)
    except SettingError as error:
        sys.exit(str(error))
    return hooks.Hooks(
        GatewaySessions(
            gateway, tool="video", messages=SESSION_MESSAGES, timeout_seconds=5
        ),
        PostgresUploads(
            lambda: psycopg.connect(database, autocommit=True, connect_timeout=10)
        ),
        create_store(StorageSettings.from_env(env)),
        limits,
        public,
    )

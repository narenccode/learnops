"""Video web service (skeleton): GET /health, a request id on every request, and the access log.

Run: `uvicorn video.web:create_app --factory --host 0.0.0.0 --port 8000` (the Docker image does).
With VIDEO_LTI_GATEWAY_URL and VIDEO_DATABASE_URL set it also serves the lesson status routes
(`video.status`), `POST /lessons` (`video.lessons.routes`), the review routes (`video.review`) and `GET /uploads-auth`, the check the proxy makes before every
`/uploads/` request (`video.uploads.routes`). The upload itself is `tusd`, and its hooks run in `video.uploads.hooks_web`. With `VIDEO_STATIC_DIR` it also serves the built pages at `/app/`. No media route yet (nothing under `.pending/` or `.trash/` may ever
be served as media, design section 9).
"""

import logging
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from video import messages
from video.config import Settings, load_or_exit
from video.health import Health, health_payload
from video.logs import LOGGER_NAME, configure_logging

if TYPE_CHECKING:
    from gateway_session import SessionSource

    from media_paths.signing import HmacSigner
    from video.checkpoints.routes import Checkpoints
    from video.lessons.routes import LessonForm
    from video.player.placement import PlacementParts
    from video.player.progress import ProgressParts
    from video.player.routes import PlayerParts
    from video.review.routes import Review
    from video.status.repository import Lessons
    from video.uploads.checks import UploadLimits
    from video.uploads.repository import Uploads

SERVICE_NAME = "video-web"
REQUEST_ID_HEADER = "X-Request-Id"
# A caller may supply an id so that a request can be followed across services. Anything else is replaced.
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

log = logging.getLogger("video.web")


def _status_parts(
    env: Mapping[str, str],
) -> "tuple[SessionSource, Lessons, str] | None":
    gateway = env.get("VIDEO_LTI_GATEWAY_URL", "").strip()
    database = env.get("VIDEO_DATABASE_URL", "").strip()
    public = env.get("GATEWAY_BASE_URL", "").strip()  # the address users open, for CSRF
    web = ("http://", "https://")
    if not (gateway.startswith(web) and public.startswith(web) and database):
        return None
    # Imported here, so a service without these settings starts without the shared libraries.
    import psycopg
    from gateway_session import GatewaySessions

    from video.status.repository import PostgresLessons
    from video.status.routes import SESSION_MESSAGES

    def connect() -> Any:
        return psycopg.connect(database, autocommit=True, connect_timeout=10)

    sessions = GatewaySessions(
        gateway, tool="video", messages=SESSION_MESSAGES, timeout_seconds=5
    )

    def store() -> Any:
        from media_storage.config import StorageSettings, create_store

        return create_store(StorageSettings.from_env(env))

    return (
        sessions,
        PostgresLessons(connect, store, env.get("MEDIA_BASE_URL", "")),
        public,
    )


def _serve_pages(app: FastAPI, env: Mapping[str, str]) -> None:
    """Serve the built pages at /app/, with security headers, when `VIDEO_STATIC_DIR` names a folder that
    holds them (the Docker image does). The pages use relative links, so a path prefix in front of the service
    works; the launch address must end in `/app/`."""
    raw = env.get("VIDEO_STATIC_DIR", "").strip()
    if raw and (Path(raw) / "index.html").is_file():
        from video.pages import Pages

        app.mount("/app", Pages(directory=raw, env=env), name="pages")


def _postgres_uploads(env: Mapping[str, str]) -> "Uploads":
    import psycopg

    from video.uploads.repository import PostgresUploads

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return PostgresUploads(
        lambda: psycopg.connect(database, autocommit=True, connect_timeout=10)
    )


def _postgres_review(env: Mapping[str, str]) -> "Review":
    import psycopg

    from media_storage.config import StorageSettings, create_store
    from video.review.service import PostgresReview

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return PostgresReview(
        lambda: psycopg.connect(database, autocommit=True, connect_timeout=10),
        lambda: create_store(StorageSettings.from_env(env)),
        env.get("MEDIA_BASE_URL", ""),
    )


def _checkpoints_on(env: Mapping[str, str]) -> bool:
    """FEATURE_CHECKPOINTS (EXT-05): only "true" turns it on. Kept equal to `drafting.enabled`, which a
    test checks; it is repeated here so that the web service need not import the model interface."""
    return env.get("FEATURE_CHECKPOINTS", "").strip().lower() == "true"


def _postgres_checkpoints(env: Mapping[str, str]) -> "Checkpoints":
    import psycopg

    from media_storage.config import StorageSettings, create_store
    from video.checkpoints.service import PostgresCheckpoints

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return PostgresCheckpoints(
        lambda: psycopg.connect(database, autocommit=True, connect_timeout=10),
        lambda: create_store(StorageSettings.from_env(env)),
    )


def _player_on(env: Mapping[str, str]) -> bool:
    """FEATURE_PLAYER (EXT-05): only "true" turns the player on."""
    return env.get("FEATURE_PLAYER", "").strip().lower() == "true"


def _placement_parts(env: Mapping[str, str]) -> "PlacementParts":
    import psycopg

    from video.player.placement import PlacementParts, PostgresPlacements

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return PlacementParts(
        PostgresPlacements(
            lambda: psycopg.connect(database, autocommit=True, connect_timeout=10)
        )
    )


def _progress_on(env: Mapping[str, str]) -> bool:
    return _player_on(env) and env.get("FEATURE_PLAYER_PROGRESS", "") == "true"


def _progress_parts(env: Mapping[str, str]) -> "ProgressParts":
    import psycopg

    from video.player.progress import PostgresProgress, ProgressParts

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return ProgressParts(
        PostgresProgress(
            lambda: psycopg.connect(database, autocommit=True, connect_timeout=10)
        )
    )


def _media_auth_signer(env: Mapping[str, str]) -> "HmacSigner | None":
    """The signer whose addresses the proxy asks about; None unless MEDIA_SIGNING=hmac."""
    from media_paths.signing import HmacSigner, create_media_signer

    if env.get("MEDIA_SIGNING") != "hmac":
        return None
    signer = create_media_signer(env)
    assert isinstance(signer, HmacSigner)
    return signer


def _player_parts(env: Mapping[str, str]) -> "PlayerParts":
    import psycopg

    from media_paths.signing import create_media_signer
    from media_storage.config import StorageSettings, create_store
    from video.player.media_auth import url_ttl
    from video.player.core import activity_hosts
    from video.player.repository import PostgresPlayer
    from video.player.routes import PlayerParts

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return PlayerParts(
        PostgresPlayer(
            lambda: psycopg.connect(database, autocommit=True, connect_timeout=10)
        ),
        lambda: create_store(StorageSettings.from_env(env)),
        lambda: create_media_signer(env),
        url_ttl(env),
        activity_hosts(env),
    )


def _postgres_form(env: Mapping[str, str]) -> "LessonForm":
    import psycopg

    from video.lessons.repository import PostgresLessonForm

    database = env.get("VIDEO_DATABASE_URL", "").strip()
    return PostgresLessonForm(
        lambda: psycopg.connect(database, autocommit=True, connect_timeout=10)
    )


def create_app(
    settings: Settings | None = None,
    *,
    status: "tuple[SessionSource, Lessons, str] | None" = None,
    uploads: "Uploads | None" = None,
    form: "LessonForm | None" = None,
    review: "Review | None" = None,
    checkpoints: "Checkpoints | None" = None,
    player: "PlayerParts | None" = None,
    placement: "PlacementParts | None" = None,
    media_auth: "HmacSigner | None" = None,
    progress: "ProgressParts | None" = None,
    upload_limits: "UploadLimits | None" = None,
) -> FastAPI:
    """`status`, `uploads`, `form`, `review`, `checkpoints`, `player` and `upload_limits` are for tests; the service builds them from the environment."""
    settings = settings or load_or_exit(os.environ)
    # Under uvicorn nothing has set up logging yet, so do it here; a caller that already did (the
    # tests do) keeps its own handler.
    if not logging.getLogger(LOGGER_NAME).handlers:
        configure_logging(settings.log_level)

    # No interactive docs: the skeleton exposes only what a route below declares.
    app = FastAPI(
        title="LearnOps Video", docs_url=None, redoc_url=None, openapi_url=None
    )

    @app.middleware("http")
    async def request_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        supplied = request.headers.get(REQUEST_ID_HEADER, "")
        request_id = supplied if VALID_REQUEST_ID.match(supplied) else str(uuid.uuid4())
        started = time.perf_counter()
        status = 500
        error_type: str | None = None
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception as error:  # noqa: BLE001 - logged by class name only, then answered as a 500
            error_type = type(error).__name__
            response = JSONResponse(
                {"detail": messages.INTERNAL_ERROR}, status_code=500
            )
        response.headers[REQUEST_ID_HEADER] = request_id

        # The route template ("/api/lessons/{id}"), never the raw path, query or headers: any of them
        # can hold a token or a name. An unmatched path is not logged at all.
        route = request.scope.get("route")
        template = getattr(route, "path", None)
        action = f"{request.method} {template}" if template else "unmatched"
        extra: dict[str, object] = {
            "request_id": request_id,
            "action": action,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        if error_type:
            extra["error_type"] = error_type
        who = getattr(request.state, "principal", None)
        if who is not None:  # from a checked session; never a name or email
            extra["user"] = who.sub
            extra["course"] = who.context_id
        log.info("request", extra=extra)
        return response

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return health_payload(SERVICE_NAME)

    parts = status or _status_parts(os.environ)
    if parts is None:
        log.warning(messages.STATUS_OFF, extra={"action": "start"})
    else:
        from video.lessons.routes import add_lesson_route
        from video.review.routes import add_review_routes
        from video.status.routes import add_status_routes
        from video.uploads.checks import UploadLimits
        from video.uploads.routes import add_upload_auth
        from video.uploads.settings_route import add_upload_settings_route

        add_status_routes(app, *parts)
        add_lesson_route(app, parts[0], form or _postgres_form(os.environ), parts[2])
        add_upload_auth(
            app, parts[0], uploads or _postgres_uploads(os.environ), parts[2]
        )
        add_review_routes(
            app, parts[0], review or _postgres_review(os.environ), parts[2]
        )
        # Checkpoint questions (FR-V-14): the routes exist only when a service is given (tests) or
        # FEATURE_CHECKPOINTS=true; the service is built from the environment then.
        if checkpoints is None and _checkpoints_on(os.environ):
            checkpoints = _postgres_checkpoints(os.environ)
        if checkpoints is not None:
            from video.checkpoints.routes import add_checkpoint_routes

            add_checkpoint_routes(app, parts[0], checkpoints, parts[2])
        # The lecture player (FR-X-02): off unless FEATURE_PLAYER=true or parts are given (tests).
        if player is None and _player_on(os.environ):
            player = _player_parts(os.environ)
        if player is not None:
            from video.player.routes import add_player_routes

            add_player_routes(app, parts[0], player)
        if placement is None and _player_on(os.environ):
            placement = _placement_parts(os.environ)
        if placement is not None:
            from video.player.placement import add_placement_routes

            add_placement_routes(app, parts[0], placement, base_url=parts[2])
        if media_auth is None and _player_on(os.environ):
            media_auth = _media_auth_signer(os.environ)
        if media_auth is not None:
            from video.player.media_auth import add_media_auth

            add_media_auth(app, media_auth)
        # Watch progress is personal data: its own switch, on top of the player's (FR-X-13).
        if progress is None and _progress_on(os.environ):
            progress = _progress_parts(os.environ)
        if progress is not None:
            from video.player.progress import add_progress_routes

            add_progress_routes(app, parts[0], progress, base_url=parts[2])
        add_upload_settings_route(
            app, parts[0], upload_limits or UploadLimits.from_env(os.environ)
        )

    _serve_pages(app, os.environ)
    return app

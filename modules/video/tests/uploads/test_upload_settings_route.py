"""FR-V-01: the chunk size is configurable, so the page asks the service for it (`GET /upload-settings`)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE
from video.config import Settings
from video.uploads.checks import SettingError, UploadLimits
from video.web import create_app

from upload_fakes import BASE, COOKIE, MENTOR, Sessions
from test_upload_auth_route import Lessons


def client(env: dict[str, str] | None = None, cookie: bool = True) -> TestClient:
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(MENTOR), Lessons(), BASE),
        upload_limits=UploadLimits.from_env(env or {}),
    )
    found = TestClient(app, base_url="https://testserver")
    if cookie:
        found.cookies.set(SESSION_COOKIE, COOKIE)
    return found


def test_the_default_is_90_mb_parts_and_a_4_gb_file() -> None:
    answer = client().get("/upload-settings")
    assert answer.status_code == 200
    assert answer.json() == {"chunk_bytes": 90 * 1024**2, "max_bytes": 4 * 1024**3}
    assert answer.headers["Cache-Control"] == "no-store"


def test_the_configured_chunk_size_is_what_is_sent() -> None:
    answer = client({"UPLOAD_CHUNK_MB": "50"}).get("/upload-settings")
    assert answer.json()["chunk_bytes"] == 50 * 1024**2


def test_a_signed_in_session_is_needed() -> None:
    answer = client(cookie=False).get("/upload-settings")
    assert answer.status_code == 401
    assert "chunk_bytes" not in answer.text


@pytest.mark.parametrize("value", ["0", "96", "x", "-5", "9" * 30])
def test_a_chunk_size_above_the_proxy_limit_or_not_a_number_is_refused_at_start(
    value: str,
) -> None:
    with pytest.raises(SettingError):
        UploadLimits.from_env({"UPLOAD_CHUNK_MB": value})

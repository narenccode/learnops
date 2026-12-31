"""FR-X-11 (part): the proxy's check of an `hmac` address, and the player's expiry. Keys made at run."""

import secrets
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from media_paths.signing import HmacSigner
from video.config import Settings
from video.player.media_auth import url_ttl
from video.web import create_app

from test_player_routes import Sessions, client, get

PATH = "courses/intro/01-a/01-b/720p.mp4"
SIGNER = HmacSigner("https://media.invalid/media", secrets.token_hex(32))


def auth_client() -> TestClient:
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(), object(), "https://gateway.invalid"),  # type: ignore[arg-type]
        media_auth=SIGNER,
    )
    return TestClient(app, base_url="https://testserver")


def ask(uri: str | None) -> Any:
    headers = {} if uri is None else {"X-Original-URI": uri}
    return auth_client().get("/media-auth", headers=headers)


def signed(path: str = PATH) -> str:
    parts = urlsplit(SIGNER.sign(path))
    return f"{parts.path}?{parts.query}"


def test_a_signed_address_passes_without_a_session() -> None:
    assert ask(signed()).status_code == 204


@pytest.mark.parametrize(
    "uri",
    [
        None,
        "",
        f"/media/{PATH}",
        signed().replace("720p", "360p"),
        signed().replace("/media/", "/other/"),
        signed().replace("/media/", "/media/../"),
        signed() + "0",
    ],
)
def test_anything_else_is_refused(uri: str | None) -> None:
    assert ask(uri).status_code == 403


def test_the_route_is_absent_unless_hmac_signing_is_on() -> None:
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(), object(), "https://gateway.invalid"),  # type: ignore[arg-type]
    )
    assert "/media-auth" not in [getattr(r, "path", "") for r in app.routes]


def test_expiring_addresses_say_when_they_expire(make_lesson: Any) -> None:
    store = make_lesson()
    plain = get(client(store)).json()
    assert plain["urls_expire_at"] is None
    api = client(store, make_signer=lambda: SIGNER)
    answer = get(api).json()
    assert datetime.fromisoformat(answer["urls_expire_at"]).tzinfo is not None
    assert "signature=" in answer["tracks"][0]["url"]


@pytest.mark.parametrize(("given", "ttl"), [("", 3600), ("600", 600)])
def test_the_lifetime_is_a_setting(given: str, ttl: int) -> None:
    assert url_ttl({"MEDIA_URL_TTL_S": given}) == ttl


@pytest.mark.parametrize("given", ["59", "604801", "1h", "-60"])
def test_a_bad_lifetime_stops_the_start(given: str) -> None:
    with pytest.raises(ValueError, match="MEDIA_URL_TTL_S"):
        url_ttl({"MEDIA_URL_TTL_S": given})

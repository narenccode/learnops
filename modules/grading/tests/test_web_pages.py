"""The built review pages at /app/ (GRADING_STATIC_DIR; design §6.1, PRD SEC-05).

The pages are static and hold no data, so they are the one mount the course-access check lets
through; these tests keep that exception exactly as narrow as app.py says.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.staticfiles import StaticFiles

from grading import messages
from grading.web.app import create_app, unguarded_routes
from grading.web.config import ConfigError, WebSettings
from page_server import Pages, content_security_policy

INDEX = "<!doctype html><title>Grading assistant</title>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A stand-in for `npm run build`: index.html and one hashed asset."""
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-abc123.js").write_text(
        "console.log(1)", encoding="utf-8"
    )
    return tmp_path


def serving(dist: Path) -> FastAPI:
    return create_app(WebSettings.from_env({"GRADING_STATIC_DIR": str(dist)}))


def test_the_pages_are_served_at_app_with_the_page_servers_headers(dist: Path) -> None:
    answer = TestClient(serving(dist)).get("/app/")
    assert answer.status_code == 200
    assert answer.text == INDEX
    assert answer.headers["content-security-policy"] == content_security_policy()
    assert "frame-ancestors 'self'" in answer.headers["content-security-policy"]
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert answer.headers["referrer-policy"] == "no-referrer"
    assert answer.headers["cache-control"] == "no-cache"


def test_hashed_assets_may_be_cached_but_the_page_may_not(dist: Path) -> None:
    answer = TestClient(serving(dist)).get("/app/assets/index-abc123.js")
    assert answer.status_code == 200
    assert "immutable" in answer.headers["cache-control"]


def test_the_api_still_answers_beside_the_pages(dist: Path) -> None:
    answer = TestClient(serving(dist)).get("/health")
    assert answer.status_code == 200


def test_without_the_setting_nothing_is_served_at_app() -> None:
    app = create_app(WebSettings.from_env({}))
    assert WebSettings.from_env({"GRADING_STATIC_DIR": "  "}).static_dir is None
    assert TestClient(app).get("/app/").status_code == 404


def test_a_folder_without_the_built_pages_stops_the_service_at_start(
    tmp_path: Path,
) -> None:
    with pytest.raises(ConfigError) as refused:
        WebSettings.from_env({"GRADING_STATIC_DIR": str(tmp_path)})
    assert str(refused.value) == messages.CONFIG_NO_PAGES.format(
        name="GRADING_STATIC_DIR"
    )
    # The message names the setting, never the path.
    assert str(tmp_path) not in str(refused.value)


def test_the_pages_are_the_only_mount_the_route_check_lets_through(dist: Path) -> None:
    assert unguarded_routes(serving(dist)) == []


def test_another_app_mounted_at_app_is_still_reported(dist: Path) -> None:
    app = create_app(WebSettings())
    app.mount("/app", StaticFiles(directory=str(dist)))
    assert unguarded_routes(app) == ["Mount /app"]


def test_the_page_server_mounted_anywhere_else_is_still_reported(dist: Path) -> None:
    app = create_app(WebSettings())
    app.mount("/pages", Pages(directory=str(dist), policy=content_security_policy()))
    assert unguarded_routes(app) == ["Mount /pages"]


def serving_behind(dist: Path, prefix: str) -> FastAPI:
    return create_app(
        WebSettings.from_env(
            {"GRADING_STATIC_DIR": str(dist), "GRADING_PUBLIC_PREFIX": prefix}
        )
    )


def test_app_without_a_slash_keeps_the_public_prefix(dist: Path) -> None:
    # nginx removes /grading before the request arrives, so the redirect must put it back.
    answer = TestClient(serving_behind(dist, "/grading")).get(
        "/app", follow_redirects=False
    )
    assert answer.status_code == 308
    assert answer.headers["location"] == "/grading/app/"


def test_app_without_a_slash_and_no_prefix_redirects_to_app(dist: Path) -> None:
    answer = TestClient(serving(dist)).get("/app", follow_redirects=False)
    assert answer.status_code == 308
    assert answer.headers["location"] == "/app/"


@pytest.mark.parametrize(
    "bad",
    [
        "grading",
        "/grading/",
        "/",
        "/a b",
        "//x",
        "/a?b",
        "/.",
        "/..",
        "/grading/..",
        "/grading/./x",
        "/a/../b",
    ],
)
def test_a_bad_public_prefix_stops_the_service_at_start(bad: str) -> None:
    with pytest.raises(ConfigError) as refused:
        WebSettings.from_env({"GRADING_PUBLIC_PREFIX": bad})
    assert str(refused.value) == messages.CONFIG_BAD_PREFIX.format(
        name="GRADING_PUBLIC_PREFIX"
    )


@pytest.mark.parametrize(
    "good", ["/grading", "/a.b", "/.well-known", "/..a", "/a../b", "/grading/v1.2"]
)
def test_a_prefix_with_dots_inside_a_name_is_allowed(good: str) -> None:
    assert WebSettings.from_env({"GRADING_PUBLIC_PREFIX": good}).public_prefix == good


def test_an_empty_public_prefix_means_none() -> None:
    assert WebSettings.from_env({"GRADING_PUBLIC_PREFIX": "  "}).public_prefix == ""


def test_the_redirect_route_does_not_open_the_route_check(dist: Path) -> None:
    assert unguarded_routes(serving_behind(dist, "/grading")) == []


def test_another_route_at_app_is_still_reported(dist: Path) -> None:
    app = serving_behind(dist, "/grading")

    @app.get("/app")
    def other() -> dict[str, str]:  # pragma: no cover - never called
        return {}

    assert unguarded_routes(app) != []

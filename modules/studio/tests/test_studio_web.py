"""OPS-03 and OPS-04 for the web service: GET /health, request ids, and what the access log may hold."""

import re
import hashlib
import base64
import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studio import __version__
from studio.config import Settings
from studio.logs import configure_logging
from studio.web import create_app


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


@pytest.fixture
def client(log_stream: io.StringIO) -> TestClient:
    return TestClient(create_app(Settings.from_env({})), raise_server_exceptions=False)


def access_lines(stream: io.StringIO) -> list[dict[str, object]]:
    parsed = [json.loads(line) for line in stream.getvalue().splitlines() if line]
    return [line for line in parsed if line["event"] == "request"]


def test_health_returns_status_service_and_version(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "studio-web",
        "version": __version__,
    }


def test_a_valid_request_id_is_kept_and_an_invalid_one_is_replaced(
    client: TestClient,
) -> None:
    kept = client.get("/health", headers={"X-Request-Id": "abc-12345678"})
    assert kept.headers["X-Request-Id"] == "abc-12345678"
    replaced = client.get("/health", headers={"X-Request-Id": "bad id with spaces"})
    assert replaced.headers["X-Request-Id"] != "bad id with spaces"
    assert len(replaced.headers["X-Request-Id"]) >= 8


def test_every_request_is_logged_with_id_action_and_status(
    client: TestClient, log_stream: io.StringIO
) -> None:
    response = client.get("/health")
    (line,) = access_lines(log_stream)
    assert line["request_id"] == response.headers["X-Request-Id"]
    assert line["action"] == "GET /health"
    assert line["status"] == 200
    assert line["user"] is None and line["course"] is None
    assert isinstance(line["duration_ms"], int | float)


def test_query_strings_and_headers_never_reach_the_log(
    client: TestClient, log_stream: io.StringIO
) -> None:
    client.get(
        "/health?token=query-secret-123",
        headers={"Authorization": "Bearer header-secret-456"},
    )
    text = log_stream.getvalue()
    assert "query-secret-123" not in text
    assert "header-secret-456" not in text


def test_an_unknown_path_is_logged_as_unmatched_without_the_path(
    client: TestClient, log_stream: io.StringIO
) -> None:
    response = client.get("/nope-secret-path-789")
    assert response.status_code == 404
    (line,) = access_lines(log_stream)
    assert line["action"] == "unmatched"
    assert "nope-secret-path-789" not in log_stream.getvalue()


def test_an_unhandled_error_is_a_500_and_the_log_has_the_class_not_the_text(
    log_stream: io.StringIO,
) -> None:
    app = create_app(Settings.from_env({}))

    def boom() -> None:
        raise ValueError("secret-detail-from-a-file")

    app.add_api_route("/boom", boom)
    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert "secret-detail-from-a-file" not in response.text
    assert "secret-detail-from-a-file" not in log_stream.getvalue()
    (line,) = access_lines(log_stream)
    assert line["status"] == 500
    assert line["error_type"] == "ValueError"


def test_the_interactive_docs_are_not_exposed(client: TestClient) -> None:
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_the_image_starts_uvicorn_without_its_own_access_log() -> None:
    # uvicorn's access line prints the raw path and query string, which OPS-04 forbids in logs.
    dockerfile = Path(__file__).resolve().parents[1] / "Dockerfile"
    assert "--no-access-log" in dockerfile.read_text(encoding="utf-8")


def test_the_built_pages_are_served_at_app_when_a_folder_is_set(tmp_path: Path) -> None:
    from fastapi import FastAPI

    from studio.web import _serve_pages

    (tmp_path / "secret.txt").write_text("outside", encoding="utf-8")
    pages = tmp_path / "dist"
    pages.mkdir()
    (pages / "index.html").write_text("<title>pages</title>", encoding="utf-8")
    app = FastAPI()
    _serve_pages(app, {"STUDIO_STATIC_DIR": str(pages)})
    client = TestClient(app)
    assert "<title>pages</title>" in client.get("/app/").text
    assert client.get("/app/..%2fsecret.txt").status_code == 404
    assert client.get("/app/missing.js").status_code == 404
    assert client.post("/app/").status_code == 405


def test_app_without_the_slash_redirects_to_a_relative_address(tmp_path: Path) -> None:
    from urllib.parse import urljoin

    from fastapi import FastAPI

    from studio.web import _serve_pages

    (tmp_path / "index.html").write_text("<title>pages</title>", encoding="utf-8")
    app = FastAPI()
    _serve_pages(app, {"STUDIO_STATIC_DIR": str(tmp_path)})
    response = TestClient(app).get("/app", follow_redirects=False)
    assert response.status_code == 308
    # Relative, so a prefix and https set by the proxy in front are kept (no host, no scheme, no leading slash).
    assert response.headers["location"] == "app/"
    assert (
        urljoin("https://tools.example/studio/app", "app/")
        == "https://tools.example/studio/app/"
    )


def test_app_without_the_slash_is_not_redirected_when_no_pages_are_served(
    tmp_path: Path,
) -> None:
    from fastapi import FastAPI

    from studio.web import _serve_pages

    app = FastAPI()
    _serve_pages(app, {})
    assert TestClient(app).get("/app", follow_redirects=False).status_code == 404


def test_no_pages_are_served_without_a_folder_or_an_index(tmp_path: Path) -> None:
    from fastapi import FastAPI

    from studio.web import _serve_pages

    for env in ({}, {"STUDIO_STATIC_DIR": ""}, {"STUDIO_STATIC_DIR": str(tmp_path)}):
        app = FastAPI()
        _serve_pages(app, env)
        assert TestClient(app).get("/app/").status_code == 404


def test_the_pages_carry_security_headers_that_allow_the_preview_style(
    tmp_path: Path,
) -> None:
    """SEC-05: only the service's own scripts and styles. The cleaned HTML may align a table cell with a style
    attribute and hold an image written as data, so those two, and nothing wider, are let through."""
    from fastapi import FastAPI

    from studio.web import _serve_pages

    (tmp_path / "index.html").write_text("<title>pages</title>", encoding="utf-8")
    app = FastAPI()
    _serve_pages(app, {"STUDIO_STATIC_DIR": str(tmp_path)})
    client = TestClient(app)
    source = (
        Path(__file__).resolve().parents[1] / "frontend" / "src" / "previewFrame.ts"
    )
    found = re.search(r'FRAME_CSS =\s*"([^"]*)"', source.read_text(encoding="utf-8"))
    assert found is not None
    digest = base64.b64encode(hashlib.sha256(found.group(1).encode()).digest()).decode()
    for path in ("/app/",):
        headers = client.get(path).headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["referrer-policy"] == "no-referrer"
        assert headers["cache-control"] == "no-cache"
        policy = [
            part.strip() for part in headers["content-security-policy"].split(";")
        ]
        assert "default-src 'self'" in policy
        assert "script-src 'self'" in policy
        assert f"style-src 'self' 'sha256-{digest}'" in policy
        assert "style-src-attr 'unsafe-inline'" in policy
        assert "img-src 'self' data:" in policy
        assert "frame-ancestors 'self'" in policy

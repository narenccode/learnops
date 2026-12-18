"""SEC-05: the built pages carry cache, content-type and Content-Security-Policy headers. Test data."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from video.pages import content_security_policy, frame_ancestors
from video.web import _serve_pages


def client(tmp_path: Path, env: dict[str, str] | None = None) -> TestClient:
    (tmp_path / "assets").mkdir(exist_ok=True)
    (tmp_path / "index.html").write_text("<title>x</title>", encoding="utf-8")
    (tmp_path / "assets" / "app-abc123.js").write_text("1", encoding="utf-8")
    app = FastAPI()
    _serve_pages(app, {"VIDEO_STATIC_DIR": str(tmp_path), **(env or {})})
    return TestClient(app)


def test_every_page_response_has_nosniff_a_policy_and_no_referrer(
    tmp_path: Path,
) -> None:
    for path in ("/app/", "/app/assets/app-abc123.js"):
        headers = client(tmp_path).get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "default-src 'self'" in headers["Content-Security-Policy"]
        assert headers["Referrer-Policy"] == "no-referrer"


def test_the_page_is_never_cached_and_hashed_files_are_cached_for_a_year(
    tmp_path: Path,
) -> None:
    made = client(tmp_path)
    assert made.get("/app/").headers["Cache-Control"] == "no-cache"
    assert "immutable" in made.get("/app/assets/app-abc123.js").headers["Cache-Control"]


def test_the_policy_allows_no_inline_script_no_plugins_and_no_other_base() -> None:
    policy = content_security_policy({})
    assert "script-src 'self'" in policy and "'unsafe-inline'" not in policy
    assert "object-src 'none'" in policy and "base-uri 'none'" in policy
    assert "connect-src 'self'" in policy


def test_images_and_media_come_from_the_media_server_only_when_it_is_an_https_address() -> (
    None
):
    allowed = content_security_policy(
        {"MEDIA_BASE_URL": "https://media.example.test/path"}
    )
    assert "img-src 'self' https://media.example.test;" in allowed
    assert "media-src 'self' https://media.example.test;" in allowed
    for bad in (
        "http://media.example.test",
        "https://u:p@media.example.test",
        "javascript:x",
        "",
    ):
        assert "img-src 'self';" in content_security_policy({"MEDIA_BASE_URL": bad})


def test_by_default_no_site_may_frame_the_pages_and_the_list_takes_only_https_origins() -> (
    None
):
    assert frame_ancestors({}) == "'self'"
    assert content_security_policy({}).endswith("frame-ancestors 'self'")
    listed = frame_ancestors(
        {
            "VIDEO_FRAME_ANCESTORS": "https://moodle.example.test http://plain.test * 'none' https://a.test:8443"
        }
    )
    assert listed == "'self' https://moodle.example.test https://a.test:8443"


@pytest.mark.parametrize("attempt", ["/app/..%2fx", "/app/%2e%2e/x"])
def test_headers_do_not_open_a_way_out_of_the_folder(
    tmp_path: Path, attempt: str
) -> None:
    assert client(tmp_path).get(attempt).status_code == 404

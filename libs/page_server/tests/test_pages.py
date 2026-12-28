"""SEC-05: built pages carry cache, content-type, referrer and Content-Security-Policy headers. Test data."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from page_server import Pages, content_security_policy, frame_ancestors, https_origin


def client(tmp_path: Path, policy: str = "default-src 'self'") -> TestClient:
    (tmp_path / "assets").mkdir(exist_ok=True)
    (tmp_path / "index.html").write_text("<title>x</title>", encoding="utf-8")
    (tmp_path / "assets" / "app-abc123.js").write_text("1", encoding="utf-8")
    app = FastAPI()
    app.mount("/app", Pages(directory=str(tmp_path), policy=policy), name="pages")
    return TestClient(app)


def test_every_page_response_has_nosniff_the_policy_and_no_referrer(
    tmp_path: Path,
) -> None:
    policy = content_security_policy()
    for path in ("/app/", "/app/assets/app-abc123.js"):
        headers = client(tmp_path, policy).get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Content-Security-Policy"] == policy
        assert headers["Referrer-Policy"] == "no-referrer"


def test_the_page_is_never_cached_and_hashed_files_are_cached_for_a_year(
    tmp_path: Path,
) -> None:
    made = client(tmp_path)
    assert made.get("/app/").headers["Cache-Control"] == "no-cache"
    assert "immutable" in made.get("/app/assets/app-abc123.js").headers["Cache-Control"]


def test_the_policy_allows_no_inline_script_no_plugins_no_other_base_and_no_framing() -> (
    None
):
    policy = content_security_policy()
    assert "script-src 'self'" in policy and "'unsafe-inline'" not in policy
    assert "object-src 'none'" in policy and "base-uri 'none'" in policy
    assert "connect-src 'self'" in policy and "img-src 'self';" in policy
    assert policy.endswith("frame-ancestors 'self'")


def test_images_and_media_come_from_the_media_server_only_when_it_is_an_https_address() -> (
    None
):
    allowed = content_security_policy(media_base_url="https://media.example.test/path")
    assert "img-src 'self' https://media.example.test;" in allowed
    assert "media-src 'self' https://media.example.test;" in allowed


@pytest.mark.parametrize(
    "address",
    ["http://media.example.test", "https://u:p@media.example.test", "javascript:x", "", "https://[x",
     "https://a.test:99999999", "https://exa mple.test", "https://a.test:65536", "https://a.test:99999",
     "https://a.test:0", "https://a.test:00000", "https://a.test:x"],
)  # fmt: skip
def test_anything_but_a_plain_https_address_is_not_a_source(address: str) -> None:
    assert https_origin(address) is None
    assert "img-src 'self';" in content_security_policy(media_base_url=address)


@pytest.mark.parametrize(
    "address",
    ["https://a.test/'none'", "https://a.test/x;script-src *", "https://a.test?q=1"],
)
def test_only_the_origin_of_an_address_reaches_the_header(address: str) -> None:
    # Intended: a base address with a path or query is reduced to its origin (README, "Policy").
    assert https_origin(address) == "https://a.test"


@pytest.mark.parametrize("port", ["1", "443", "8443", "65535"])
def test_a_port_from_1_to_65535_is_kept(port: str) -> None:
    assert https_origin(f"https://a.test:{port}/media") == f"https://a.test:{port}"


def test_framing_sites_are_https_origins_only() -> None:
    listed = frame_ancestors(
        "https://moodle.example.test http://plain.test * 'none' https://a.test:8443"
    )
    assert listed == "'self' https://moodle.example.test https://a.test:8443"
    assert content_security_policy(frame_sites="https://m.test").endswith(
        "frame-ancestors 'self' https://m.test"
    )


@pytest.mark.parametrize("attempt", ["/app/..%2fx", "/app/%2e%2e/x"])
def test_headers_do_not_open_a_way_out_of_the_folder(
    tmp_path: Path, attempt: str
) -> None:
    assert client(tmp_path).get(attempt).status_code == 404

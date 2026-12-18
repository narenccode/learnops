"""FR-V-10, C-08: the lesson detail tells the page where the media server is, without storing a URL."""

import pytest

from video.snippet.core import usable_base
from video.web import _status_parts


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://media.lab.invalid", "https://media.lab.invalid"),
        ("  https://media.lab.invalid/  ", "https://media.lab.invalid"),
        ("https://media.lab.invalid/files/", "https://media.lab.invalid/files"),
    ],
)
def test_a_plain_https_address_is_used_without_a_trailing_slash(
    raw: str, expected: str
) -> None:
    assert usable_base(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "http://media.lab.invalid",
        "https://",
        "https://h/?a=1",
        "https://h/#top",
        "https://user:made-up@h.invalid",
        "https://user@h.invalid",
        "ftp://h.invalid",
        # Malformed values that make urllib raise, or that it would otherwise let through.
        "https://[",
        "https://[::1",
        "https://::1]",
        "https://h:notaport",
        "https://h:99999999",
        "https://:443",  # a port but no host name
        "https://:",
        "https:///path",
        "https://ho st.invalid",
        "https://h\n.invalid",
        "https://h\t.invalid",
        "https://h.invalid/a b",
        "https://h\x00.invalid",
    ],
)
def test_anything_else_gives_an_empty_address(raw: str) -> None:
    assert usable_base(raw) == ""


def test_the_status_service_gets_the_media_address_from_the_environment() -> None:
    env = {
        "VIDEO_LTI_GATEWAY_URL": "http://gateway.invalid:8000",
        "GATEWAY_BASE_URL": "https://gateway.invalid",
        "VIDEO_DATABASE_URL": "postgresql://video:CHANGE_ME@db:5432/learnops",
        "MEDIA_BASE_URL": "https://media.lab.invalid/",
    }
    parts = _status_parts(env)
    assert parts is not None
    assert parts[1].media_base == "https://media.lab.invalid"  # type: ignore[attr-defined]
    env["MEDIA_BASE_URL"] = "http://not-https.invalid"
    other = _status_parts(env)
    assert other is not None and other[1].media_base == ""  # type: ignore[attr-defined]


@pytest.mark.parametrize("bad", ["https://[", "https://[::1", "https://h:notaport"])
def test_a_malformed_media_address_does_not_stop_the_service_from_starting(
    bad: str,
) -> None:
    env = {
        "VIDEO_LTI_GATEWAY_URL": "http://gateway.invalid:8000",
        "GATEWAY_BASE_URL": "https://gateway.invalid",
        "VIDEO_DATABASE_URL": "postgresql://video:CHANGE_ME@db:5432/learnops",
        "MEDIA_BASE_URL": bad,
    }
    parts = _status_parts(env)
    assert parts is not None
    assert parts[1].media_base == ""  # type: ignore[attr-defined]

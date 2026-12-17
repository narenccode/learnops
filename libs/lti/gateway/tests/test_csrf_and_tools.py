"""The checker and Studio launch routes, and CSRF (SEC-01, SEC-09, ADR 0001 OI-20). Test data."""

from __future__ import annotations

import pytest

from lti.gateway.app import SESSION_COOKIE
from lti.gateway.config import GatewayConfigError, config_from_env
from lti.gateway.csrf import csrf_ok, csrf_token
from lti.gateway.routing import Tool, role_allowed
from lti.gateway.tests.test_gateway import ENV, FakeVerifier, client_for, launch

OPTIONAL = {
    "CHECKER_APP_URL": "https://gateway.test/checker/",
    "STUDIO_APP_URL": "https://gateway.test/studio/",
}
BASE = "https://gateway.test"


@pytest.mark.parametrize("tool", ["checker", "studio"])
def test_a_launch_reaches_its_tool_and_has_a_session(tool: str) -> None:
    client = client_for(config_from_env({**ENV, **OPTIONAL}), FakeVerifier())
    response = launch(client, tool)
    assert response.status_code == 303
    assert response.headers["location"] == f"https://gateway.test/{tool}"
    session = client.get("/lti/session", params={"tool": tool})
    assert session.status_code == 200 and session.json()["tool"] == tool


@pytest.mark.parametrize("tool", ["checker", "studio"])
def test_a_tool_without_an_address_is_not_offered(tool: str) -> None:
    verifier = FakeVerifier()
    client = client_for(config_from_env(ENV), verifier)
    assert launch(client, tool).status_code == 404
    assert verifier.launch_calls == 0
    login = client.get(
        "/lti/login", params={"target_link_uri": f"{BASE}/lti/launch/{tool}"}
    )
    assert login.status_code == 404
    assert (
        client.get("/lti/session", params={"tool": tool}).json()["error"]
        == "tool_unknown"
    )


@pytest.mark.parametrize("tool", [Tool.CHECKER, Tool.STUDIO])
def test_a_learner_is_not_allowed(tool: Tool) -> None:
    assert not role_allowed(tool, "learner")


def test_an_optional_address_must_be_https() -> None:
    with pytest.raises(GatewayConfigError, match="CHECKER_APP_URL"):
        config_from_env({**ENV, "CHECKER_APP_URL": "http://elsewhere.test/"})


def test_the_session_answer_carries_the_csrf_token_of_that_session() -> None:
    client = client_for(config_from_env(ENV), FakeVerifier())
    launch(client, "video")
    first = client.cookies.get(SESSION_COOKIE)
    answer = client.get("/lti/session").json()
    assert first and answer["csrf_token"] == csrf_token(first) != first
    launch(client, "video")  # a new session has a new token
    assert client.get("/lti/session").json()["csrf_token"] != answer["csrf_token"]


def _check(header: str | None, origin: str | None, expected: str = "t0ken") -> bool:
    return csrf_ok(expected=expected, header=header, origin=origin, base_url=BASE)


@pytest.mark.parametrize("origin", [BASE, f"{BASE}:443", "https://GATEWAY.test"])
def test_the_right_token_from_our_site_passes(origin: str) -> None:
    assert _check("t0ken", origin)


@pytest.mark.parametrize(
    "header, origin",
    [
        (None, BASE),
        ("", BASE),
        ("other", BASE),
        ("t0kén", BASE),
        ("t0ken", None),
        ("t0ken", "null"),
        ("t0ken", "https://evil.test"),
        ("t0ken", "http://gateway.test"),
        ("t0ken", "https://gateway.test:8443"),
        ("t0ken", "https://gateway.test.evil.test"),
        ("t0ken", "https://gateway.test:x"),
    ],
)
def test_anything_else_is_refused(header: str | None, origin: str | None) -> None:
    assert not _check(header, origin)


def test_an_empty_expected_token_never_passes() -> None:
    assert not _check("", BASE, expected="")

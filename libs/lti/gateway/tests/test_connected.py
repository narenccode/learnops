"""The gateway with the real launch validator, end to end (SEC-01, EXT-07).

Only the platform's signing key is replaced: the token is signed here with a test key.
"""

from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from lti.gateway.app import SESSION_COOKIE, app_from_env, create_app, validator_for
from lti.gateway.config import config_from_env
from lti.gateway.sessions import InMemorySessionStore
from lti.gateway.tests.test_gateway import ENV
from lti.launch import CLAIM, ROLE_LEARNER, LaunchValidator
from lti.tests.test_launch import CLIENT_ID, ISS, PLATFORM_KEY, claims, sign

VIDEO = "https://gateway.test/lti/launch/video"


def client() -> TestClient:
    config = config_from_env(ENV)
    registered = validator_for(config)
    validator = LaunchValidator(
        registered._registrations.values(),
        resolve_key=lambda _r, _t: PLATFORM_KEY.public_key(),
    )
    app = create_app(config, verifier=validator, store=InMemorySessionStore())
    return TestClient(app, base_url="https://gateway.test", follow_redirects=False)


def log_in(browser: TestClient) -> dict[str, str]:
    """Start a login for the video tool; return the query sent on to Moodle."""
    response = browser.get(
        "/lti/login",
        params={
            "iss": ISS,
            "client_id": CLIENT_ID,
            "login_hint": "hint-1",
            "target_link_uri": VIDEO,
        },
    )
    assert response.status_code == 302
    return {
        k: v[0]
        for k, v in parse_qs(urlsplit(response.headers["location"]).query).items()
    }


def post(browser: TestClient, query: dict[str, str], **overrides: object) -> int:
    body = claims(query["nonce"], **{CLAIM + "target_link_uri": VIDEO, **overrides})
    form = {"id_token": sign(body), "state": query["state"]}
    return int(browser.post("/lti/launch/video", data=form).status_code)


def test_mentor_logs_in_launches_and_has_a_session() -> None:
    browser = client()
    query = log_in(browser)
    assert query["redirect_uri"] == VIDEO
    assert post(browser, query) == 303
    session = browser.get("/lti/session", params={"tool": "video"}).json()
    assert session["launch"]["role"] == "mentor"
    assert session["launch"]["context"]["id"] == "42"


def test_learner_launch_is_refused_and_leaves_no_session() -> None:
    browser = client()
    query = log_in(browser)
    assert post(browser, query, **{CLAIM + "roles": [ROLE_LEARNER]}) == 403
    assert SESSION_COOKIE not in browser.cookies


def test_login_and_keys_go_to_the_two_addresses_that_are_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fetched: list[str] = []

    class Keys:
        def __init__(self, url: str, **_: object) -> None:
            fetched.append(url)

        def get_signing_key_from_jwt(self, _token: str) -> object:
            return SimpleNamespace(key=PLATFORM_KEY.public_key())

    monkeypatch.setattr("lti.launch.jwt.PyJWKClient", Keys)
    browser = TestClient(
        app_from_env({**ENV, "LTI_DEPLOYMENT_ID": "7"}),
        base_url="https://gateway.test",
        follow_redirects=False,
    )
    login = browser.get(
        "/lti/login",
        params={
            "iss": ISS,
            "client_id": CLIENT_ID,
            "login_hint": "hint-1",
            "target_link_uri": VIDEO,
        },
    )
    assert login.headers["location"].startswith(ENV["LTI_AUTH_LOGIN_URL"] + "?")
    query = {
        k: v[0] for k, v in parse_qs(urlsplit(login.headers["location"]).query).items()
    }
    assert post(browser, query, **{CLAIM + "deployment_id": "7"}) == 303
    assert fetched == [ENV["LTI_PLATFORM_JWKS_URL"]]
    # The configured deployment is the only one accepted.
    assert post(browser, log_in(browser)) == 401


@pytest.mark.parametrize("variable", ["LTI_ISSUER", "LTI_CLIENT_ID"])
def test_app_from_env_checks_logins_instead_of_answering_503(variable: str) -> None:
    browser = TestClient(
        app_from_env({**ENV, variable: "https://other.test"}),
        base_url="https://gateway.test",
        follow_redirects=False,
    )
    response = browser.get(
        "/lti/login",
        params={
            "iss": ENV["LTI_ISSUER"],
            "client_id": ENV["LTI_CLIENT_ID"],
            "login_hint": "hint-1",
            "target_link_uri": VIDEO,
        },
    )
    assert response.status_code == 401  # not this registration

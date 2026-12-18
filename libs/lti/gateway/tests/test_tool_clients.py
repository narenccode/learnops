"""One client id per tool in the gateway settings (SEC-01). Test data."""

from __future__ import annotations

import pytest

from lti.gateway.app import validator_for
from lti.gateway.config import GatewayConfigError, config_from_env
from lti.gateway.routing import Tool
from lti.gateway.tests.test_gateway import ENV
from lti.launch import LaunchValidator
from lti.shared import LaunchRefused


def test_without_per_tool_settings_one_registration_serves_every_tool() -> None:
    (shared,) = config_from_env(ENV).registrations()
    assert shared.client_id == "test-client"
    assert shared.launch_urls == frozenset(
        {
            "https://gateway.test/lti/launch/video",
            "https://gateway.test/lti/launch/grading",
        }
    )


def test_a_tool_with_its_own_client_id_leaves_the_shared_one() -> None:
    env = {
        **ENV,
        "LTI_CLIENT_ID_VIDEO": "video-client",
        "LTI_DEPLOYMENT_ID_VIDEO": "7, 8",
    }
    shared, video = config_from_env(env).registrations()
    assert shared.launch_urls == frozenset({"https://gateway.test/lti/launch/grading"})
    assert (video.client_id, video.deployment_ids) == (
        "video-client",
        frozenset({"7", "8"}),
    )
    assert video.launch_urls == frozenset({"https://gateway.test/lti/launch/video"})
    assert Tool.VIDEO in config_from_env(env).tool_clients


@pytest.mark.parametrize(
    "extra",
    [
        {"LTI_CLIENT_ID_VIDEO": "only-a-client"},
        {"LTI_DEPLOYMENT_ID_VIDEO": "only-a-deployment"},
        {"LTI_CLIENT_ID_VIDEO": "test-client", "LTI_DEPLOYMENT_ID_VIDEO": "7"},
        {
            "LTI_CLIENT_ID_VIDEO": "same",
            "LTI_DEPLOYMENT_ID_VIDEO": "7",
            "LTI_CLIENT_ID_GRADING": "same",
            "LTI_DEPLOYMENT_ID_GRADING": "8",
        },
    ],
)
def test_a_half_or_repeated_setting_is_refused(extra: dict[str, str]) -> None:
    with pytest.raises(GatewayConfigError):
        config_from_env({**ENV, **extra})


def _login(
    validator: LaunchValidator, client_id: str, tool: str, deployment: str
) -> None:
    """Start a login the way Moodle does; a refusal raises LaunchRefused."""
    url = f"https://gateway.test/lti/launch/{tool}"
    validator.login_redirect(
        {
            "iss": ENV["LTI_ISSUER"],
            "client_id": client_id,
            "lti_deployment_id": deployment,
            "login_hint": "hint",
            "target_link_uri": url,
            "lti_message_hint": "message",
        },
        url,
    )


def test_the_running_gateways_validator_uses_the_per_tool_settings() -> None:
    # Through validator_for, which app_from_env uses: the settings must reach the validator.
    env = {
        **ENV,
        "LTI_CLIENT_ID_VIDEO": "video-client",
        "LTI_DEPLOYMENT_ID_VIDEO": "7",
    }
    validator = validator_for(config_from_env(env))
    _login(validator, "video-client", "video", "7")  # accepted at its own tool
    with pytest.raises(LaunchRefused) as wrong_tool:
        _login(validator, "video-client", "grading", "7")
    assert wrong_tool.value.reason == "client_id_wrong_tool"
    with pytest.raises(LaunchRefused) as default_on_video:
        _login(validator, "test-client", "video", "1")
    assert default_on_video.value.reason == "client_id_wrong_tool"
    _login(
        validator, "test-client", "grading", "1"
    )  # the default still serves the others


def test_a_setting_for_a_tool_without_an_address_says_what_to_set() -> None:
    env = {
        **ENV,
        "LTI_CLIENT_ID_STUDIO": "studio-client",
        "LTI_DEPLOYMENT_ID_STUDIO": "9",
    }
    with pytest.raises(GatewayConfigError, match="STUDIO_APP_URL"):
        config_from_env(env)

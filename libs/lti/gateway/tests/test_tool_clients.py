"""One client id per tool in the gateway settings (SEC-01). Test data."""

from __future__ import annotations

import pytest

from lti.gateway.config import GatewayConfigError, config_from_env
from lti.gateway.routing import Tool
from lti.gateway.tests.test_gateway import ENV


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

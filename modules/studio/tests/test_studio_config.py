"""OPS-02: all configuration comes from environment variables, with safe defaults and clear errors."""

import pytest

from studio.config import ConfigError, Settings


def test_defaults_when_nothing_is_set() -> None:
    settings = Settings.from_env({})
    assert settings.log_level == "INFO"
    assert settings.web_port == 8000
    assert settings.worker_poll_seconds == 5.0
    assert settings.worker_health_port == 8001


def test_values_are_read_from_the_environment() -> None:
    settings = Settings.from_env(
        {
            "STUDIO_LOG_LEVEL": "debug",
            "STUDIO_WEB_PORT": "9000",
            "STUDIO_WORKER_POLL_SECONDS": "2.5",
            "STUDIO_WORKER_HEALTH_PORT": "9001",
        }
    )
    assert settings.log_level == "DEBUG"  # lower case is accepted
    assert settings.web_port == 9000
    assert settings.worker_poll_seconds == 2.5
    assert settings.worker_health_port == 9001


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("STUDIO_LOG_LEVEL", "LOUD"),
        ("STUDIO_WEB_PORT", "abc"),
        ("STUDIO_WEB_PORT", "0"),
        ("STUDIO_WEB_PORT", "70000"),
        ("STUDIO_WORKER_HEALTH_PORT", "-1"),
        ("STUDIO_WORKER_POLL_SECONDS", "0"),
        ("STUDIO_WORKER_POLL_SECONDS", "-3"),
        ("STUDIO_WORKER_POLL_SECONDS", "soon"),
        ("STUDIO_WORKER_POLL_SECONDS", "nan"),
        ("STUDIO_WORKER_POLL_SECONDS", "inf"),
    ],
)
def test_a_bad_value_is_refused_and_the_message_names_the_variable(
    name: str, value: str
) -> None:
    with pytest.raises(ConfigError) as error:
        Settings.from_env({name: value})
    message = str(error.value)
    assert name in message
    assert "Set" in message  # says what to do next (PRD UI-05)


def test_an_empty_value_counts_as_not_set() -> None:
    assert Settings.from_env({"STUDIO_WEB_PORT": ""}).web_port == 8000


def test_the_gateway_settings_default_to_not_set() -> None:
    settings = Settings.from_env({})
    assert settings.lti_gateway_url is None
    assert settings.lti_gateway_timeout_seconds == 5.0


def test_the_gateway_address_is_read_and_a_trailing_slash_is_dropped() -> None:
    settings = Settings.from_env(
        {
            "STUDIO_LTI_GATEWAY_URL": " https://gateway.example.test:8443/lti-gw/ ",
            "STUDIO_LTI_GATEWAY_TIMEOUT_SECONDS": "2",
        }
    )
    assert settings.lti_gateway_url == "https://gateway.example.test:8443/lti-gw"
    assert settings.lti_gateway_timeout_seconds == 2.0


@pytest.mark.parametrize(
    "value",
    [
        "gateway:8000",
        "ftp://gateway",
        "file:///etc/passwd",
        "http://",
        "http://user:pw@gateway",
        "http://gateway?x=1",
        "http://gateway#frag",
        "http://gateway:0",
        "http://gateway:notaport",
    ],
)
def test_a_gateway_address_that_is_not_a_plain_web_address_is_refused(
    value: str,
) -> None:
    with pytest.raises(ConfigError) as caught:
        Settings.from_env({"STUDIO_LTI_GATEWAY_URL": value})
    assert "STUDIO_LTI_GATEWAY_URL" in str(caught.value)

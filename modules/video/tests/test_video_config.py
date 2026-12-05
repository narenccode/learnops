"""OPS-02: all configuration comes from environment variables, with safe defaults and clear errors."""

import pytest

from video.config import ConfigError, Settings


def test_defaults_when_nothing_is_set() -> None:
    settings = Settings.from_env({})
    assert settings.log_level == "INFO"
    assert settings.web_port == 8000
    assert settings.worker_poll_seconds == 5.0
    assert settings.worker_health_port == 8001


def test_values_are_read_from_the_environment() -> None:
    settings = Settings.from_env(
        {
            "VIDEO_LOG_LEVEL": "debug",
            "VIDEO_WEB_PORT": "9000",
            "VIDEO_WORKER_POLL_SECONDS": "2.5",
            "VIDEO_WORKER_HEALTH_PORT": "9001",
        }
    )
    assert settings.log_level == "DEBUG"  # lower case is accepted
    assert settings.web_port == 9000
    assert settings.worker_poll_seconds == 2.5
    assert settings.worker_health_port == 9001


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("VIDEO_LOG_LEVEL", "LOUD"),
        ("VIDEO_WEB_PORT", "abc"),
        ("VIDEO_WEB_PORT", "0"),
        ("VIDEO_WEB_PORT", "70000"),
        ("VIDEO_WORKER_HEALTH_PORT", "-1"),
        ("VIDEO_WORKER_POLL_SECONDS", "0"),
        ("VIDEO_WORKER_POLL_SECONDS", "-3"),
        ("VIDEO_WORKER_POLL_SECONDS", "soon"),
        ("VIDEO_WORKER_POLL_SECONDS", "nan"),
        ("VIDEO_WORKER_POLL_SECONDS", "inf"),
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
    assert Settings.from_env({"VIDEO_WEB_PORT": ""}).web_port == 8000


def test_other_modules_variables_are_ignored() -> None:
    # The Studio skeleton reads STUDIO_*; a shared .env must not make Video fail.
    assert Settings.from_env({"STUDIO_WEB_PORT": "abc"}).web_port == 8000

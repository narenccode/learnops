"""OPS-02: all configuration comes from environment variables, with safe defaults and clear errors."""

import pytest

from studio.config import ConfigError, Settings
from studio.package_zip import Limits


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


# --- uploads (SEC-05, design section 12 item 30: decided by owner and peer, kept as settings) --------

MB = 1024 * 1024


def test_the_upload_limits_default_to_the_designs_proposal() -> None:
    settings = Settings.from_env({})
    assert settings.max_upload_bytes == 50 * MB
    assert settings.max_unzipped_bytes == 200 * MB
    assert settings.max_zip_entries == 5000
    assert settings.limits() == Limits()


def test_the_upload_limits_are_read_from_the_environment() -> None:
    settings = Settings.from_env(
        {
            "STUDIO_MAX_UPLOAD_MB": " 10 ",
            "STUDIO_MAX_UNZIPPED_MB": "30",
            "STUDIO_MAX_ZIP_ENTRIES": "100",
        }
    )
    limits = settings.limits()
    assert limits.max_upload_bytes == 10 * MB
    assert limits.max_unzipped_bytes == 30 * MB
    assert limits.max_entries == 100
    # The other limits of the zip are not settings: they keep their values.
    assert limits.max_path_bytes == Limits().max_path_bytes
    assert limits.max_depth == Limits().max_depth


@pytest.mark.parametrize(
    "name", ["STUDIO_MAX_UPLOAD_MB", "STUDIO_MAX_UNZIPPED_MB", "STUDIO_MAX_ZIP_ENTRIES"]
)
@pytest.mark.parametrize(
    "value", ["0", "-5", "abc", "1.5", "nan", "inf", "1e3", "1_000", "999999999999"]
)
def test_a_bad_upload_limit_is_refused_and_the_message_names_the_variable(
    name: str, value: str
) -> None:
    with pytest.raises(ConfigError) as caught:
        Settings.from_env({name: value})
    assert name in str(caught.value)


def test_an_empty_upload_limit_counts_as_not_set() -> None:
    assert Settings.from_env({"STUDIO_MAX_UPLOAD_MB": " "}).max_upload_bytes == 50 * MB


def test_the_public_address_defaults_to_not_set_and_is_read_without_a_trailing_slash() -> (
    None
):
    assert Settings.from_env({}).public_url is None
    settings = Settings.from_env(
        {"GATEWAY_BASE_URL": " https://gateway.example.test/ "}
    )
    assert settings.public_url == "https://gateway.example.test"


@pytest.mark.parametrize(
    "value", ["gateway", "ftp://gateway", "http://u:p@gateway", "http://gateway?x=1"]
)
def test_a_public_address_that_is_not_a_plain_web_address_is_refused(
    value: str,
) -> None:
    with pytest.raises(ConfigError) as caught:
        Settings.from_env({"GATEWAY_BASE_URL": value})
    assert "GATEWAY_BASE_URL" in str(caught.value)


def test_the_build_settings_default_to_a_minute_utc_and_the_two_protected_defaults_only() -> (
    None
):
    settings = Settings.from_env({})
    assert settings.worker_lease_seconds == 60.0
    assert settings.build_timezone == "UTC"
    assert settings.protected_idnumbers == ()


def test_the_build_settings_are_read_from_the_environment() -> None:
    settings = Settings.from_env(
        {
            "STUDIO_WORKER_LEASE_SECONDS": "120",
            "STUDIO_BUILD_TIMEZONE": " Asia/Kolkata ",
            "STUDIO_PROTECTED_IDNUMBERS": " wk-01-guide , other-id ,",
        }
    )
    assert settings.worker_lease_seconds == 120.0
    assert settings.build_timezone == "Asia/Kolkata"
    assert settings.protected_idnumbers == ("wk-01-guide", "other-id")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("STUDIO_WORKER_LEASE_SECONDS", "0"),
        ("STUDIO_WORKER_LEASE_SECONDS", "soon"),
        ("STUDIO_WORKER_LEASE_SECONDS", "nan"),
        ("STUDIO_BUILD_TIMEZONE", "Mars/Base"),
        ("STUDIO_BUILD_TIMEZONE", "../etc/passwd"),
        ("STUDIO_PROTECTED_IDNUMBERS", "Not An Id!"),
    ],
)
def test_a_bad_build_setting_is_refused_and_the_message_names_the_variable(
    name: str, value: str
) -> None:
    with pytest.raises(ConfigError) as error:
        Settings.from_env({name: value})
    assert name in str(error.value)
    assert "Set" in str(error.value)


def test_the_validation_config_adds_the_sites_protected_idnumbers_to_the_defaults() -> (
    None
):
    settings = Settings.from_env({"STUDIO_PROTECTED_IDNUMBERS": "wk-01-guide"})
    assert set(settings.validation_config().protected_idnumbers) == {"wk-01-guide"}

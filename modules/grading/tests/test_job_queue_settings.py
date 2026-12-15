"""The job queue's settings (design §6.3: GRADING_JOB_LEASE_S, GRADING_JOB_MAX_ATTEMPTS)."""

from __future__ import annotations

import pytest

from grading.jobs.queue import QueueSettings, SettingsError, load_queue_settings


def test_the_defaults_are_the_designs() -> None:
    assert load_queue_settings({}) == QueueSettings(lease_s=120, max_attempts=5)


def test_the_environment_sets_both() -> None:
    settings = load_queue_settings(
        {"GRADING_JOB_LEASE_S": "300", "GRADING_JOB_MAX_ATTEMPTS": "3"}
    )
    assert settings == QueueSettings(lease_s=300, max_attempts=3)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GRADING_JOB_LEASE_S", "9"),
        ("GRADING_JOB_LEASE_S", "3601"),
        ("GRADING_JOB_LEASE_S", "two"),
        ("GRADING_JOB_LEASE_S", ""),
        ("GRADING_JOB_LEASE_S", "1e3"),
        ("GRADING_JOB_MAX_ATTEMPTS", "0"),
        ("GRADING_JOB_MAX_ATTEMPTS", "21"),
        ("GRADING_JOB_MAX_ATTEMPTS", "-1"),
        ("GRADING_JOB_MAX_ATTEMPTS", "٣"),  # an Arabic-Indic digit: int() takes it
    ],
)
def test_a_value_outside_its_range_is_refused_with_the_name_only(
    name: str, value: str
) -> None:
    with pytest.raises(SettingsError) as raised:
        load_queue_settings({name: value})
    message = str(raised.value)
    assert name in message
    if value and not value.lstrip("-").isascii() or value in ("two", "1e3"):
        assert value not in message  # the value is not echoed

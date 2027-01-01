"""FR-S-12 (slice 3b, design 15.7): how long drafts are kept.

The setting is read from the environment with a safe default, and a value that makes no sense stops the service
with a sentence that names the variable (PRD OPS-02).
"""

from __future__ import annotations

import pytest

from studio.config import ConfigError, Settings


def test_the_default_is_thirty_days() -> None:
    assert Settings.from_env({}).practice_retention_days == 30


def test_empty_or_blank_means_the_default() -> None:
    for raw in ("", " "):
        settings = Settings.from_env({"STUDIO_PRACTICE_RETENTION_DAYS": raw})
        assert settings.practice_retention_days == 30


def test_values_are_read_from_the_environment() -> None:
    high = Settings.from_env({"STUDIO_PRACTICE_RETENTION_DAYS": "365"})
    low = Settings.from_env({"STUDIO_PRACTICE_RETENTION_DAYS": "1"})
    assert (high.practice_retention_days, low.practice_retention_days) == (365, 1)


@pytest.mark.parametrize("raw", ["0", "366", "-1", "30.5", "a month", "٣٠"])
def test_a_retention_outside_one_to_365_days_stops_the_service(raw: str) -> None:
    with pytest.raises(ConfigError) as refused:
        Settings.from_env({"STUDIO_PRACTICE_RETENTION_DAYS": raw})
    assert "STUDIO_PRACTICE_RETENTION_DAYS" in str(refused.value)
    assert "365" in str(refused.value)

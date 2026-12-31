"""FR-S-12 (slice 3b, design 15.5): how many questions a draft asks for and how long drafts are kept.

Both are read from the environment with safe defaults, and a value that makes no sense stops the service
with a sentence that names the variable (PRD OPS-02).
"""

from __future__ import annotations

import pytest

from studio.config import ConfigError, Settings


def test_the_defaults_are_three_questions_and_thirty_days() -> None:
    settings = Settings.from_env({})
    assert settings.practice_questions == 3
    assert settings.practice_retention_days == 30


def test_empty_or_blank_means_the_default() -> None:
    settings = Settings.from_env(
        {"STUDIO_PRACTICE_QUESTIONS": " ", "STUDIO_PRACTICE_RETENTION_DAYS": ""}
    )
    assert (settings.practice_questions, settings.practice_retention_days) == (3, 30)


def test_values_are_read_from_the_environment() -> None:
    settings = Settings.from_env(
        {"STUDIO_PRACTICE_QUESTIONS": "10", "STUDIO_PRACTICE_RETENTION_DAYS": "365"}
    )
    assert (settings.practice_questions, settings.practice_retention_days) == (10, 365)
    low = Settings.from_env(
        {"STUDIO_PRACTICE_QUESTIONS": "1", "STUDIO_PRACTICE_RETENTION_DAYS": "1"}
    )
    assert (low.practice_questions, low.practice_retention_days) == (1, 1)


@pytest.mark.parametrize(
    "raw", ["0", "11", "-1", "1.5", "three", "1e1", "٣", "3 questions"]
)
def test_a_question_count_outside_one_to_ten_stops_the_service(raw: str) -> None:
    with pytest.raises(ConfigError) as refused:
        Settings.from_env({"STUDIO_PRACTICE_QUESTIONS": raw})
    assert "STUDIO_PRACTICE_QUESTIONS" in str(refused.value)
    assert "1" in str(refused.value) and "10" in str(refused.value)


@pytest.mark.parametrize("raw", ["0", "366", "-1", "30.5", "a month", "٣٠"])
def test_a_retention_outside_one_to_365_days_stops_the_service(raw: str) -> None:
    with pytest.raises(ConfigError) as refused:
        Settings.from_env({"STUDIO_PRACTICE_RETENTION_DAYS": raw})
    assert "STUDIO_PRACTICE_RETENTION_DAYS" in str(refused.value)
    assert "365" in str(refused.value)

"""The similarity settings (design §3.1; FR-G-04)."""

from __future__ import annotations

import pytest

from grading import messages
from grading.jobs.queue import SettingsError
from grading.similarity.fingerprint import Method
from grading.similarity.settings import SimilaritySettings, load_similarity_settings


def test_the_provisional_defaults() -> None:
    settings = load_similarity_settings({})
    assert settings == SimilaritySettings()
    assert settings.method == Method(k=7, window=4)
    assert settings.method.version == "winnow1-k7-w4"
    assert settings.threshold("code") == 0.5
    assert settings.threshold("report") == 0.4
    assert settings.max_cohort == 200  # Q49 (guide, 20 Dec 2026)


def test_an_unknown_threshold_kind_is_refused() -> None:
    settings = SimilaritySettings()
    with pytest.raises(ValueError, match="kind must be 'code' or 'report'"):
        settings.threshold("repository")


def test_each_setting_is_read() -> None:
    settings = load_similarity_settings(
        {
            "GRADING_SIMILARITY_K": "9",
            "GRADING_SIMILARITY_WINDOW": "6",
            "GRADING_SIMILARITY_THRESHOLD_CODE": "0.65",
            "GRADING_SIMILARITY_THRESHOLD_REPORT": "1",
            "GRADING_SIMILARITY_MAX_COHORT": "50",
        }
    )
    assert settings.method.version == "winnow1-k9-w6"
    assert settings.max_cohort == 50
    assert (settings.threshold_code, settings.threshold_report) == (0.65, 1.0)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GRADING_SIMILARITY_K", "2"),
        ("GRADING_SIMILARITY_K", "51"),
        ("GRADING_SIMILARITY_K", "seven"),
        ("GRADING_SIMILARITY_WINDOW", "0"),
        ("GRADING_SIMILARITY_WINDOW", " 4"),
        ("GRADING_SIMILARITY_MAX_COHORT", "1"),
        ("GRADING_SIMILARITY_MAX_COHORT", "1001"),
    ],
)
def test_a_bad_whole_number_is_refused_with_its_name(name: str, value: str) -> None:
    with pytest.raises(SettingsError) as refused:
        load_similarity_settings({name: value})
    assert name in str(refused.value)


@pytest.mark.parametrize(
    "value",
    [
        "0",
        "0.0",
        "1.5",
        "1.01",
        "-0.5",
        ".5",
        "0.5 ",
        "1e-1",
        "0.1234",
        "abc",
        "",
        "０.5",
    ],
)
def test_a_bad_threshold_is_refused_with_its_name_not_its_value(value: str) -> None:
    name = "GRADING_SIMILARITY_THRESHOLD_CODE"
    with pytest.raises(SettingsError) as refused:
        load_similarity_settings({name: value})
    assert str(refused.value) == messages.SIMILARITY_THRESHOLD_RANGE.format(
        name=name, default=0.5
    )

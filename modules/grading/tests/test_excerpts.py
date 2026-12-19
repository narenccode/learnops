"""Report excerpts: best-effort scrubbing, the cap and its settings (PRD C3.5 "What is kept"; design
§9.4, §9.5; E6, SEC-07). Made-up text only."""

from __future__ import annotations

import pytest

from grading.excerpts import (
    EMAIL_REMOVED,
    PHONE_REMOVED,
    URL_REMOVED,
    ExcerptSettings,
    excerpt,
    load_excerpt_settings,
    scrub,
)
from grading.jobs.queue import SettingsError


@pytest.mark.parametrize(
    ("text", "scrubbed"),
    [
        ("Write to asha.k+lab@example.org today.", f"Write to {EMAIL_REMOVED} today."),
        (
            "Call +91 98450 12345 or 080-4567-8901.",
            f"Call {PHONE_REMOVED} or {PHONE_REMOVED}.",
        ),
        ("Clone https://asha:s3cret@git.example.org/r.git", f"Clone {URL_REMOVED}"),
        (
            "See https://api.example.org/v1?id=4&token=abc123 now",
            f"See {URL_REMOVED} now",
        ),
        ("Key in https://example.org/x?API_KEY=zz", f"Key in {URL_REMOVED}"),
    ],
    ids=[
        "email",
        "phone numbers",
        "user and password in a URL",
        "token in a query",
        "key, any case",
    ],
)
def test_emails_phone_numbers_and_credential_urls_are_removed(
    text: str, scrubbed: str
) -> None:
    assert scrub(text) == scrubbed


@pytest.mark.parametrize(
    "text",
    [
        "The demo is at https://example.org/demo?page=2 and works.",
        "We used Python 3.12 on 18-12-2026 with 2 CPUs and 512 MB.",
        "Version 1.2.3, port 8030, issue #466, 98450 lines.",
        "Its id is abc1234567890xyz.",
    ],
    ids=["plain link", "dates and versions", "short numbers", "digits inside a word"],
)
def test_ordinary_report_text_is_left_as_it_is(text: str) -> None:
    assert scrub(text) == text


def test_a_text_under_the_cap_is_kept_whole_and_not_marked() -> None:
    assert excerpt("x" * 10, 10) == excerpt("x" * 10, 11)
    cut = excerpt("x" * 10, 10)
    assert (cut.text, cut.truncated) == ("x" * 10, False)


def test_a_longer_text_is_cut_at_the_cap_and_marked_truncated() -> None:
    cut = excerpt("y" * 11, 10)
    assert (cut.text, cut.truncated) == ("y" * 10, True)


def test_the_cap_counts_the_scrubbed_text() -> None:
    # The marker is longer than the address: a cap that fits the scrubbed text keeps it whole.
    text = "Mail a@example.org thanks"
    clean = scrub(text)
    assert len(clean) == len(f"Mail {EMAIL_REMOVED} thanks")
    cut = excerpt(text, len(clean))
    assert (cut.text, cut.truncated) == (clean, False)


def test_the_settings_default_to_30_days_and_8000_characters() -> None:
    assert load_excerpt_settings({}) == ExcerptSettings(30, 8000)
    assert load_excerpt_settings(
        {"GRADING_RETENTION_DAYS": "7", "GRADING_EXCERPT_MAX_CHARS_REPORT": "2000"}
    ) == ExcerptSettings(7, 2000)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GRADING_RETENTION_DAYS", "0"),
        ("GRADING_RETENTION_DAYS", "thirty"),
        ("GRADING_EXCERPT_MAX_CHARS_REPORT", "100"),
        ("GRADING_EXCERPT_MAX_CHARS_REPORT", "8_000"),
    ],
)
def test_a_setting_out_of_range_is_refused_with_its_name(name: str, value: str) -> None:
    with pytest.raises(SettingsError, match=name):
        load_excerpt_settings({name: value})

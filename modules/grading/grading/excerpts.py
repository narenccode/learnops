"""Capped, scrubbed excerpts of the learner's report (PRD C3.5 "What is kept"; design §9.4, §9.5).

The fetch worker holds the full report text in memory only. What it stores is `excerpt()`: the text
scrubbed on a best-effort basis of email addresses, phone numbers and URLs that contain credentials,
then cut at the cap. A cut excerpt is marked `truncated` (never silent). Names in free text cannot
be removed reliably; the data map says so. Pure functions: nothing here logs or stores.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from .jobs.queue import whole_number

# A URL with user information (`user:secret@host`) or a query value named like a secret.
_CREDENTIAL_URL: Final = re.compile(
    r"\b[a-z][a-z0-9+.-]*://(?:[^\s/?#@]+@\S*|[^\s?#]*\?\S*?"
    r"\b(?:token|access_token|api_key|apikey|key|password|passwd|pwd|secret|sig|signature|auth)"
    r"=\S*)",
    re.IGNORECASE,
)
_EMAIL: Final = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
)
# Ten to fifteen digits, optionally after "+", with single spaces, dots or dashes between them.
_PHONE: Final = re.compile(r"(?<![\w+])\+?\d(?:[ .-]?\d){9,14}(?!\w)")

URL_REMOVED: Final = "[link with credentials removed]"
EMAIL_REMOVED: Final = "[email removed]"
PHONE_REMOVED: Final = "[phone number removed]"

# name: (default, lowest, highest). The guide set 30 days (Q34); the caps are PRD C3.5's.
_SETTINGS: Final = {
    "GRADING_RETENTION_DAYS": (30, 1, 3650),
    "GRADING_EXCERPT_MAX_CHARS_REPORT": (8000, 500, 100_000),
}


@dataclass(frozen=True)
class ExcerptSettings:
    retention_days: int = 30
    report_max_chars: int = 8000


def load_excerpt_settings(environ: Mapping[str, str]) -> ExcerptSettings:
    """The settings from the environment; `SettingsError` names one out of range."""
    return ExcerptSettings(
        retention_days=whole_number("GRADING_RETENTION_DAYS", environ, _SETTINGS),
        report_max_chars=whole_number(
            "GRADING_EXCERPT_MAX_CHARS_REPORT", environ, _SETTINGS
        ),
    )


@dataclass(frozen=True)
class Excerpt:
    text: str
    truncated: bool


def scrub(text: str) -> str:
    """Best effort: credential URLs first (they can contain "@"), then emails, then phone numbers."""
    text = _CREDENTIAL_URL.sub(URL_REMOVED, text)
    text = _EMAIL.sub(EMAIL_REMOVED, text)
    return _PHONE.sub(PHONE_REMOVED, text)


def excerpt(text: str, max_chars: int) -> Excerpt:
    """Scrubbed, then cut, so the cap counts what is stored."""
    clean = scrub(text)
    if len(clean) <= max_chars:
        return Excerpt(clean, False)
    return Excerpt(clean[:max_chars], True)

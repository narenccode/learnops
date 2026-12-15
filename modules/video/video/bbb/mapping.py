"""Where a recording belongs (B6.1: `courses/{course_slug}/live-{cohort}/{nn}-{topic_slug}/`).

NOT VERIFIED (App-C 4, docs/decisions/0006): the metadata keys below are what Moodle's BigBlueButton
activity is expected to set. No lab recording has been observed, so check them there before turning
FEATURE_BBB_INTAKE on. They are kept here, and only here.
"""

from __future__ import annotations

import re
import unicodedata

from video.bbb.client import Recording

COURSE_ID_KEY = "bbb-context-id"  # NOT VERIFIED: the Moodle course id
COHORT_KEY = "cohort"  # NOT VERIFIED: no key is known to carry the cohort
DEFAULT_COHORT = "all"
MAX_SLUG = 60


def slug(text: str) -> str:
    plain = (
        unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    )
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:MAX_SLUG].rstrip("-")


def course_id(recording: Recording) -> int | None:
    value = recording.metadata.get(COURSE_ID_KEY, "")
    ok = value.isascii() and value.isdigit() and len(value) < 19 and int(value) > 0
    return int(value) if ok else None


def cohort(recording: Recording) -> str:
    return slug(recording.metadata.get(COHORT_KEY, "")) or DEFAULT_COHORT


def topic(recording: Recording) -> str:
    return slug(recording.name) or "recording"


def title(recording: Recording) -> str:
    kept = "".join(c for c in recording.name if c.isprintable()).strip()
    return kept[:200] or "Live class"

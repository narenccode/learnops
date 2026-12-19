"""A criterion with two current decisions has no preview (FR-G-06; design §6.1, §5.3).

The write worker refuses such a version as approval_conflict, so the page must not show a writable
preview for it. The database schema (one root and one successor per event, same-criterion foreign
key) makes two heads for a criterion unreachable in stored data, so the guard is tested directly.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from grading.web.review_route import _preview

PARSED = {
    "points_total": 10,
    "criteria": [
        {"name": "Working demo", "points": 6},
        {"name": "Report", "points": 4},
    ],
}
SET = (uuid.uuid4(), None, "ok", None, "v1", datetime(2026, 12, 19))
DRAFTS: dict[str, tuple[Any, ...]] = {
    "1": ("1", 6, "ok", [], [], "Opens."),
    "2": ("2", 3, "ok", [], [], "One choice."),
}


def head(key: str, score: int) -> tuple[Any, ...]:
    after = {"score": score, "feedback": "Mentor."}
    return (key, uuid.uuid4(), "edit", after, datetime(2026, 12, 19))


def test_a_conflicting_criterion_has_no_preview() -> None:
    heads = {"1": head("1", 5), "2": head("2", 3)}
    assert _preview(PARSED, SET, DRAFTS, heads, {"1"}) is None


def test_without_a_conflict_the_same_decisions_have_a_preview() -> None:
    heads = {"1": head("1", 5), "2": head("2", 3)}
    preview = _preview(PARSED, SET, DRAFTS, heads, set())
    assert preview is not None and preview["total"] == 8

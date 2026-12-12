"""CK-01's "explained by" results in the report (FR-C-04; checker design §3.6)."""

from __future__ import annotations

import datetime

from checker.report import build_report, to_json, to_text
from checker.rules.result import Item, Result, State

EXPLAINED = Result(
    "CK-01",
    State.EXPLAINED,
    Item(3, "wk-03", "Week 3"),
    "Week 3 cannot be reached: explained by CK-04.",
    explained_by=("CK-04",),
)


def test_an_explained_item_is_listed_and_not_counted() -> None:
    report = build_report(
        [EXPLAINED], kind="mbz", name="c", run_date=datetime.date(2026, 12, 12)
    )
    assert report.exit_code == 0
    document = to_json(report)
    assert document["summary"] == {"errors": 0, "warnings": 0, "not_checked": 0}
    assert document["findings"] == []
    [entry] = document["unreachable_explained"]
    assert entry["explained_by"] == ["CK-04"] and entry["item"]["idnumber"] == "wk-03"
    text = to_text(report)
    assert "explained by CK-04" in text and "not counted as errors" in text

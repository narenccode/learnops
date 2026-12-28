"""The report of one bench run (report.json and report.md) and the side-by-side comparison.

Numbers and ids only: no submission text, no model feedback, no excerpt is written. Every report
says what it rests on (design §11.2): the set's status, whether the rubric is frozen, the split,
who wrote the reference grades, where the check results came from, and what was not measured.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from .. import messages
from .dataset import BenchSet
from .scoring import ItemResult, Summary

SCHEMA: Final = "learnops.grading.model-bench-report/v1"
JSON_NAME: Final = "report.json"
MARKDOWN_NAME: Final = "report.md"


def build_report(
    bench: BenchSet,
    provider: str,
    seen: Mapping[str, str],
    summary: Summary,
    results: Sequence[ItemResult],
    now: datetime | None = None,
) -> dict[str, Any]:
    splits: dict[str, int] = {}
    for item in bench.items:
        splits[item.split or "unknown"] = splits.get(item.split or "unknown", 0) + 1
    return {
        "schema": SCHEMA,
        "provisional": bench.status != "fixed" or not bench.rubric_frozen,
        "set": {
            "id": "b8.6",
            "status": bench.status,
            "rubric_frozen": bench.rubric_frozen,
        },
        "run": {
            "date": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
            "provider": seen.get("provider", provider),
            "model": seen.get("model"),
            "prompt_version": seen.get("prompt_version"),
        },
        "notes": {
            "splits": splits,
            "reference_grades": messages.BENCH_NOTE_REFERENCE.format(
                mentor=bench.mentor_ref
            ),
            "check_results": messages.BENCH_NOTE_CHECKS,
            "review_time": messages.BENCH_NOTE_REVIEW_TIME,
            "wrong_answer_rate": messages.BENCH_NOTE_WRONG,
            "spend_cap": messages.BENCH_NOTE_SPEND_CAP,
        },
        "not_run": dict(bench.not_run),
        "summary": asdict(summary),
        "items": [asdict(r) for r in results],
    }


def _rate(value: Any) -> str:
    return "—" if value is None else f"{value * 100:.1f} %"


def _cell(report: Mapping[str, Any], row: str) -> str:
    s = report["summary"]
    if row == "within_one_band":
        interval = s["within_one_band_interval"]
        if interval is None:
            return "—"
        return f"{_rate(s[row])} ({interval['low'] * 100:.0f}–{interval['high'] * 100:.0f} %)"
    if row in ("mean_absolute_error",):
        return "—" if s[row] is None else f"{s[row]:.2f}"
    if row == "cost_total":
        return f"{s[row]:.4f} ({s['calls_without_cost']} without cost)"
    if row == "latency_median_ms":
        return "—" if s[row] is None else f"{s[row]:.0f}"
    if isinstance(s[row], float) or s[row] is None:
        return _rate(s[row])
    return str(s[row])


ROWS: Final = (
    ("items", "Items"),
    ("drafted", "Drafted (every criterion usable)"),
    ("partial", "Partly unavailable (no total)"),
    ("unavailable", "Unavailable (no usable draft)"),
    ("transport_failures", "Transport failures (reliability)"),
    ("within_one_band", "Within one band (95 % interval)"),
    ("exact_band", "Exact band"),
    ("mean_absolute_error", "Mean absolute error (points)"),
    ("lenient_over_two_bands", "More than two bands above the reference"),
    ("criterion_exact", "Criterion score exact"),
    ("criterion_wrong_by_score", "Criterion wrong by score (Q48, score part)"),
    ("cost_total", "Cost estimate, total"),
    ("latency_median_ms", "Median latency (ms)"),
)


def markdown(reports: Sequence[Mapping[str, Any]]) -> str:
    """One column per report; the notes of the first report, which every run shares."""
    first = reports[0]
    heads = [f"{r['run']['provider']} ({r['run']['model'] or '?'})" for r in reports]
    lines = ["# Model comparison, B8.6 grading drafts (FR-M-03)", ""]
    if any(r["provisional"] for r in reports):
        lines += [messages.BENCH_PROVISIONAL_BANNER, ""]
    lines += [
        "| Measure | " + " | ".join(heads) + " |",
        "|---|" + "---|" * len(reports),
    ]
    for key, label in ROWS:
        lines.append(
            f"| {label} | " + " | ".join(_cell(r, key) for r in reports) + " |"
        )
    lines += [
        "",
        "Runs: "
        + "; ".join(
            f"{r['run']['provider']} {r['run']['date']}, prompt {r['run']['prompt_version']}"
            for r in reports
        ),
        "",
    ]
    lines += [f"- {text}" for text in first["notes"].values() if isinstance(text, str)]
    lines.append(f"- Splits: {first['notes']['splits']}")
    lines += [f"- Not run, {task}: {why}" for task, why in first["not_run"].items()]
    return "\n".join(lines) + "\n"


def write_report(folder: Path, report: Mapping[str, Any]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / JSON_NAME).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (folder / MARKDOWN_NAME).write_text(markdown([report]), encoding="utf-8")


def read_report(path: Path) -> dict[str, Any]:
    """A report.json written by `run`; ValueError when it is not one."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(
            messages.BENCH_REPORT_UNREADABLE.format(
                path=path, error=type(error).__name__
            )
        ) from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError(
            messages.BENCH_REPORT_UNREADABLE.format(path=path, error="schema")
        )
    return data

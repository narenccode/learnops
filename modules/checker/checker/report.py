"""The report of one check, as text and as JSON, from the same results (FR-C-04; design §3.6).

No command calls this yet. Passes are not listed, and a result is never described as clean: what
the rules could not judge is always counted beside the errors (guide, issue #232).
"""

import datetime
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from course_rules import messages as rule_messages
from course_rules.result import Item, Result, State

from . import __version__, messages

SEVERITIES = ("error", "warning")
# Joiners that Indic scripts and emoji need; they are "format" characters, like the ones we escape.
JOINERS = ("‌", "‍")


@dataclass(frozen=True)
class Report:
    kind: str  # "package" or "mbz"
    name: str  # the file or folder name, never a full path
    run_date: datetime.date
    findings: tuple[Result, ...]
    not_checked: tuple[Result, ...]
    explained: tuple[
        Result, ...
    ] = ()  # unreachable, caused by another finding; not counted

    def of(self, severity: str) -> tuple[Result, ...]:
        return tuple(r for r in self.findings if r.severity == severity)

    @property
    def exit_code(self) -> int:
        """OPS-05: only an error finding is a problem; `not checked` is not."""
        return 1 if self.of("error") else 0


def build_report(
    results: Iterable[Result], *, kind: str, name: str, run_date: datetime.date
) -> Report:
    findings: list[Result] = []
    not_checked: list[Result] = []
    explained: list[Result] = []
    for result in results:
        if result.severity not in SEVERITIES:
            raise ValueError(messages.REPORT_UNPLACED.format(rule=result.rule))
        if result.state == State.FINDING:
            findings.append(result)
        elif result.state == State.NOT_CHECKED:
            if not result.reason_code:
                raise ValueError(messages.REPORT_UNPLACED.format(rule=result.rule))
            not_checked.append(result)
        elif result.state == State.EXPLAINED:
            explained.append(result)
        elif result.state != State.PASS:
            raise ValueError(messages.REPORT_UNPLACED.format(rule=result.rule))
    return Report(
        kind, name, run_date, tuple(findings), tuple(not_checked), tuple(explained)
    )


def to_json(report: Report) -> dict[str, Any]:
    return {
        "checker_version": __version__,
        "input": {
            "kind": report.kind,
            "name": report.name,
            "run_date": report.run_date.isoformat(),
        },
        "summary": {
            "errors": len(report.of("error")),
            "warnings": len(report.of("warning")),
            "not_checked": len(report.not_checked),
        },
        "findings": [
            {
                "rule": r.rule,
                "severity": r.severity,
                "message": r.message,
                "fix_hint": r.fix_hint,
                "item": _item(r.item),
            }
            for r in report.findings
        ],
        # Items CK-01 cannot reach because of another finding (design §3.6).
        "unreachable_explained": [
            {
                "rule": r.rule,
                "item": _item(r.item),
                "explained_by": list(r.explained_by),
                "message": r.message,
            }
            for r in report.explained
        ],
        "not_checked": [
            {
                "rule": r.rule,
                "item": _item(r.item),
                "reason_code": r.reason_code,
                "reason": r.message,
            }
            for r in report.not_checked
        ],
    }


def to_text(report: Report) -> str:
    lines = [
        messages.REPORT_HEADER.format(
            version=__version__,
            kind=report.kind,
            name=_safe(report.name),
            run_date=report.run_date.isoformat(),
        )
    ]
    groups = (
        (messages.REPORT_ERRORS, report.of("error")),
        (messages.REPORT_WARNINGS, report.of("warning")),
        (messages.REPORT_EXPLAINED, report.explained),
        (messages.REPORT_NOT_CHECKED, report.not_checked),
    )
    for heading, results in groups:
        if results:
            lines += ["", heading.format(count=len(results))]
            for result in results:
                lines += _entry(result)
    return "\n".join([*lines, "", _summary(report)])


def _entry(result: Result) -> list[str]:
    lines = [
        messages.REPORT_ENTRY.format(rule=result.rule, text=_safe(result.message or ""))
    ]
    if result.item is not None:
        parts = (result.item.idnumber, result.item.title)
        where = [rule_messages.SECTION.format(number=result.item.section)]
        where += [_safe(part) for part in parts if part]
        lines.append(messages.REPORT_WHERE.format(where=", ".join(where)))
    if result.fix_hint:
        lines.append(messages.REPORT_FIX.format(hint=_safe(result.fix_hint)))
    return lines


def _summary(report: Report) -> str:
    counts = [_counted(len(report.of("error")), messages.REPORT_ERROR_WORD)]
    warnings = len(report.of("warning"))
    if warnings:
        counts.append(_counted(warnings, messages.REPORT_WARNING_WORD))
    skipped = messages.REPORT_SKIPPED.format(count=len(report.not_checked))
    reasons = Counter(str(r.reason_code) for r in report.not_checked)
    if reasons:
        by_code = ", ".join(f"{reasons[code]} {code}" for code in sorted(reasons))
        skipped = f"{skipped}: {by_code}"
    return ", ".join([*counts, skipped])


def _counted(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _item(item: Item | None) -> dict[str, Any]:
    if item is None:
        return {"section": None, "idnumber": None, "title": None}
    return {"section": item.section, "idnumber": item.idnumber, "title": item.title}


def _safe(text: str) -> str:
    """Course text is untrusted: a control or direction character must not reach the terminal."""
    return "".join(
        c
        if c.isprintable() or c in JOINERS or unicodedata.category(c) == "Zs"
        else c.encode("unicode_escape").decode("ascii")
        for c in text
    )

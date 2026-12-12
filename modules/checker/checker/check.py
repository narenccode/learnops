"""`checker check` for a course package folder (FR-C-04; checker design §3.6, §6.2).

One run: build the B2 model from the package, run the rules, print the report as text or JSON.
A package that fails B1 reports only the B1 errors and lists every rule as `not checked`; no model
is built and no rule judges it (guide, issue #112, 23 November 2026). Nothing is written to disk.
Rules that are not built yet are listed as `not checked`, so a result is never read as clean.
"""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from contracts import (
    DirectorySource,
    ValidationReport,
    is_known_timezone,
    validate_course_model,
)

from . import messages
from .builders import PackageInvalid, build_package_model
from .config import ConfigValue
from .errors import UsageError
from .report import Report, build_report, to_json, to_text
from .rules import Result, State, parse_model, run_rules

TIMEZONE_VARIABLE = "SITE_TIMEZONE"
CK_RULES = tuple(f"CK-{number:02d}" for number in range(1, 14))
# Rules whose code is not on `main` yet. Remove a rule here in the pull request that builds it.
NOT_BUILT = ("CK-01", "CK-02")

REASON_PACKAGE_FAILED_B1 = "package_failed_b1"
REASON_RULE_NOT_BUILT = "rule_not_built"
REASON_UNRESOLVED_NAME = "unresolved_name"


def run_check(settings: Mapping[str, ConfigValue]) -> int:
    """Check one package and print the report. Returns the exit code (OPS-05)."""
    folder = _package_folder(str(settings["input"]))
    timezone = _timezone()
    run_date = _run_date(settings.get("as-of"), timezone)
    reference = _reference(settings.get("reference-model"))
    report = _check(folder, timezone, run_date, reference)
    _use_utf8_output()
    if settings.get("json"):
        print(json.dumps(to_json(report), indent=2, ensure_ascii=False))
    else:
        print(to_text(report))
    return report.exit_code


def _check(
    folder: Path,
    timezone: str,
    run_date: datetime.date,
    reference: Mapping[str, Any] | None,
) -> Report:
    try:
        built = build_package_model(DirectorySource(folder), timezone)
    except PackageInvalid as invalid:
        results = _b1_results(invalid.report)
        results += [
            _not_checked(rule, REASON_PACKAGE_FAILED_B1, messages.CK_B1)
            for rule in CK_RULES
        ]
    else:
        results = run_rules(built.model, reference)
        results += [
            _not_checked(rule, REASON_RULE_NOT_BUILT, messages.CK_NOT_BUILT)
            for rule in NOT_BUILT
        ]
        # One entry per name, beside the rule's own entry: "not built" is about the rule, these
        # say which items it could not judge even once it is. So CK-01 can be listed several times.
        results += [
            _not_checked(
                "CK-01",
                REASON_UNRESOLVED_NAME,
                messages.CK_UNRESOLVED.format(name=name),
            )
            for name in built.unresolved
        ]
    return build_report(
        results, kind="package", name=_display_name(folder), run_date=run_date
    )


def _reference(value: ConfigValue | None) -> Mapping[str, Any] | None:
    """The template course's B2 model for CK-07, or None when none is given."""
    if not value:
        return None
    path = Path(str(value))
    try:
        model = parse_model(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise UsageError(messages.ERR_REFERENCE.format(path=path)) from None
    if not isinstance(model, dict) or not validate_course_model(model).ok:
        raise UsageError(messages.ERR_REFERENCE.format(path=path))
    return model


def _display_name(folder: Path) -> str:
    """The course folder's name. A folder just called `package` (the B8 layout) is named by its parent."""
    resolved = folder.resolve()
    return resolved.parent.name if resolved.name == "package" else resolved.name


def _b1_results(report: ValidationReport) -> list[Result]:
    """The validator's own code names the finding; the B1 rule it comes from stays in the text."""
    return [
        Result(
            rule=issue.code,
            state=State.FINDING,
            item=None,
            message=messages.B1_FINDING.format(message=issue.message, rule=issue.rule),
            fix_hint=issue.fix_hint,
        )
        for issue in report.errors
    ]


def _not_checked(rule: str, reason_code: str, message: str) -> Result:
    return Result(
        rule=rule,
        state=State.NOT_CHECKED,
        item=None,
        message=message,
        reason_code=reason_code,
    )


def _package_folder(text: str) -> Path:
    path = Path(text)
    if path.is_dir():
        return path
    raise UsageError(
        (
            messages.ERR_INPUT_KIND if path.exists() else messages.ERR_INPUT_MISSING
        ).format(path=text)
    )


def _timezone() -> str:
    value = os.environ.get(TIMEZONE_VARIABLE, "")
    if not value:
        raise UsageError(messages.ERR_NO_TIMEZONE.format(name=TIMEZONE_VARIABLE))
    if not is_known_timezone(value):
        raise UsageError(messages.BUILD_TIMEZONE.format(value=value))
    return value


def _run_date(as_of: ConfigValue | None, timezone: str) -> datetime.date:
    """The date the run treats as today: --as-of, else today in the site time zone (design §6.2)."""
    if as_of:
        return datetime.date.fromisoformat(
            str(as_of)
        )  # the command line checked its form
    return datetime.datetime.now(ZoneInfo(timezone)).date()


def _use_utf8_output() -> None:
    """Course text may hold any script; a Windows console in cp1252 must not crash on it."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")

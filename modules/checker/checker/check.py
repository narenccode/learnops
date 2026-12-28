"""`checker check` for a course package folder (FR-C-04; checker design §3.6, §6.2).

One run: build the B2 model from the package folder or the Moodle backup (.mbz), run the rules,
print the report as text or JSON.
A package that fails B1 reports only the B1 errors and lists every rule as `not checked`; no model
is built and no rule judges it (guide, issue #112, 23 November 2026). A backup that cannot be read
is not a finding about the course: the run could not happen, so it exits with 2 and says why
(design §10). Nothing is written to disk.
Rules that are not built yet are listed as `not checked`, so a result is never read as clean.
"""

from __future__ import annotations

import datetime
import io
import json
import os
import re
import sys
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from contracts import (
    DirectorySource,
    ValidationReport,
    is_known_timezone,
    validate_course_model,
)
from course_rules import messages as rule_messages
from course_rules import (
    PackageInvalid,
    Result,
    State,
    build_package_model,
    parse_model,
    run_rules,
)

from . import messages
from .builders import BackupInvalid, build_mbz_model
from .builders.mbz import DEFAULT_MAX_ENTRIES, DEFAULT_MAX_UNPACKED_BYTES
from .config import ConfigValue
from .errors import UsageError
from .report import Report, build_report, to_json, to_text

TIMEZONE_VARIABLE = "SITE_TIMEZONE"
MAX_UNPACKED_VARIABLE = "CHECKER_MAX_UNPACKED_MB"
MAX_ENTRIES_VARIABLE = "CHECKER_MAX_ARCHIVE_ENTRIES"
MEGABYTE = 1024 * 1024
CK_RULES = tuple(f"CK-{number:02d}" for number in range(1, 14))
# Rules whose code is not on `main` yet. Remove a rule here in the pull request that builds it.
NOT_BUILT: tuple[str, ...] = ()

REASON_PACKAGE_FAILED_B1 = "package_failed_b1"
REASON_RULE_NOT_BUILT = "rule_not_built"
REASON_UNRESOLVED_NAME = "unresolved_name"


def run_check(settings: Mapping[str, ConfigValue]) -> int:
    """Check one package and print the report. Returns the exit code (OPS-05)."""
    path = _input(str(settings["input"]))
    timezone = _timezone()
    run_date = _run_date(settings.get("as-of"), timezone)
    reference = _reference(settings.get("reference-model"))
    target = _target(settings.get("target-points"))
    if path.is_dir():
        if target is not None:
            raise UsageError(messages.ERR_TARGET_PACKAGE)
        report = _check(path, timezone, run_date, reference)
    else:
        report = check_backup(path, run_date, target, reference=reference)
    _use_utf8_output()
    if settings.get("json"):
        print(_json_text(to_json(report)))
    else:
        print(to_text(report))
    return report.exit_code


def package_report(folder: Path) -> Report:
    """The report of one package folder, dated today in the site time zone."""
    timezone = _timezone()
    return _check(folder, timezone, _run_date(None, timezone), None)


def backup_report(path: Path) -> tuple[Report | None, str]:
    """The report of a backup, dated today in the site time zone; no report and the reason if unreadable.

    A time zone that is not set still stops the run: that is a setting, not the backup's fault."""
    timezone = _timezone()
    run_date = _run_date(None, timezone)
    try:
        return check_backup(path, run_date), ""
    except UsageError as unreadable:
        return None, str(unreadable)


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
        results = run_rules(built.model, reference, as_of=run_date)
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


def check_backup(
    path: Path,
    run_date: datetime.date,
    target_points: Decimal | None = None,
    name: str | None = None,
    reference: Mapping[str, Any] | None = None,
) -> Report:
    """A backup builds its model or the run stops: there is no partial model to judge.

    `name` is what the report calls it, for an upload that is stored under another name."""
    try:
        built = build_mbz_model(
            path,
            total_points=target_points,
            max_unpacked_bytes=_limit(
                MAX_UNPACKED_VARIABLE, DEFAULT_MAX_UNPACKED_BYTES // MEGABYTE, "500"
            )
            * MEGABYTE,
            max_entries=_limit(MAX_ENTRIES_VARIABLE, DEFAULT_MAX_ENTRIES, "20000"),
        )
    except BackupInvalid as invalid:
        raise UsageError(str(invalid)) from invalid
    results = run_rules(built.model, reference, as_of=run_date)
    results += [
        _not_checked(rule, REASON_RULE_NOT_BUILT, messages.CK_NOT_BUILT)
        for rule in NOT_BUILT
    ]
    return build_report(results, kind="mbz", name=name or path.stem, run_date=run_date)


def _limit(variable: str, default: int, example: str) -> int:
    """A size limit from the environment (design §7), else its default."""
    text = os.environ.get(variable, "")
    if not text:
        return default
    if text.isascii() and text.isdigit() and int(text) > 0:
        return int(text)
    raise UsageError(messages.ERR_LIMIT.format(name=variable, example=example))


def _display_name(folder: Path) -> str:
    """The course folder's name. A folder just called `package` (the B8 layout) is named by its parent."""
    resolved = folder.resolve()
    return resolved.parent.name if resolved.name == "package" else resolved.name


def _target(value: ConfigValue | None) -> Decimal | None:
    """The course's graded points target, which a backup does not hold (CK-03)."""
    if value is None or value == "":
        return None
    try:
        target = Decimal(str(value))
    except InvalidOperation:
        raise UsageError(messages.ERR_TARGET) from None
    if not target.is_finite() or not 0 < target <= 1_000_000:
        raise UsageError(messages.ERR_TARGET)
    return target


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


def _input(text: str) -> Path:
    """A package folder, or a file named *.mbz. Anything else is a usage error."""
    path = Path(text)
    if path.is_dir() or (path.is_file() and path.suffix.lower() == ".mbz"):
        return path
    raise UsageError(
        (
            messages.ERR_INPUT_KIND if path.exists() else messages.ERR_INPUT_MISSING
        ).format(path=text)
    )


def today() -> datetime.date:
    """The date a check counts from: today in SITE_TIMEZONE."""
    return _run_date(None, _timezone())


def _timezone() -> str:
    value = os.environ.get(TIMEZONE_VARIABLE, "")
    if not value:
        raise UsageError(messages.ERR_NO_TIMEZONE.format(name=TIMEZONE_VARIABLE))
    if not is_known_timezone(value):
        raise UsageError(rule_messages.BUILD_TIMEZONE.format(value=value))
    return value


def _run_date(as_of: ConfigValue | None, timezone: str) -> datetime.date:
    """The date the run treats as today: --as-of, else today in the site time zone (design §6.2)."""
    if as_of:
        return datetime.date.fromisoformat(
            str(as_of)
        )  # the command line checked its form
    return datetime.datetime.now(ZoneInfo(timezone)).date()


def _json_text(document: Mapping[str, object]) -> str:
    """Readable JSON. A lone surrogate in a course title cannot be written as UTF-8, so it is
    escaped, which JSON allows; surrogates only ever occur inside strings."""
    text = json.dumps(document, indent=2, ensure_ascii=False)
    return re.sub("[\\ud800-\\udfff]", lambda m: f"\\u{ord(m.group()):04x}", text)


def _use_utf8_output() -> None:
    """Course text may hold any script; a Windows console in cp1252 must not crash on it."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")

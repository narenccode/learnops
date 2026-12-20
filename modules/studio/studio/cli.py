"""`studio validate <package>`: check a course package folder or zip (PRD FR-S-11, OPS-05).

Read-only: it unpacks a zip into a temporary folder that is removed afterwards, and writes nothing
else. Exit code 0 = no B1 errors, 1 = B1 errors found, 2 = the package could not be read or the
command was wrong. Only the B1 checks run here; the course rules (FR-S-03) are listed as "not
checked" every time, so a clean result is never read as a full check.

`record-restore` records the harness's restore report for a build (FR-S-09): see `restore_results.py`.
Exit code 1 means the report cannot be recorded for that build; `--undo` sets the build back to pending.

Both take `--config <file>` (decision 0020, `cli_config.py`): a flag beats the file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn
from uuid import UUID

from contracts import ConfigError, ValidationConfig, ValidationReport, validate_package
from contracts.source import DirectorySource
import psycopg
from audit_log import AuditError
from pydantic import ValidationError

from . import messages
from .cli_config import BadConfig, load_options
from .config import ConfigError as SettingsError
from .config import Settings, split_idnumbers
from .db import writable_connection
from .package_zip import ZipRefused, import_zip
from .restore_results import NotRecorded, RestoreReport, record_result

PROTECTED_VARIABLE = "STUDIO_PROTECTED_IDNUMBERS"
# Zero-width joiners are part of how Indic and Persian words are spelled, so they are shown as they are.
_SHOWN_FORMAT_CHARACTERS = frozenset({0x200C, 0x200D})
_NAMED_ESCAPES = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


class _Refused(Exception):
    """The command cannot run. The text is for the person at the terminal; the exit code is 2."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse repeats the offending argument, and an argument can hold a secret (OPS-04).
        raise _Refused(messages.CLI_USAGE)


def safe_text(text: str) -> str:
    """`text` with control, direction and invisible characters written out, so that course text
    cannot move the cursor, recolour the screen, reverse a line or fake a result line."""
    return "".join(_safe_character(character) for character in text)


def _safe_character(character: str) -> str:
    if character in _NAMED_ESCAPES:
        return _NAMED_ESCAPES[character]
    code = ord(character)
    category = unicodedata.category(character)
    if code in _SHOWN_FORMAT_CHARACTERS or not (
        category.startswith("C") or category in ("Zl", "Zp")
    ):
        return character
    if code < 0x100:
        return f"\\x{code:02x}"
    return f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="studio", description="Course Studio command line.")
    commands = parser.add_subparsers(
        dest="command", required=True, parser_class=_Parser
    )
    validate = commands.add_parser(
        "validate",
        help="Check a course package folder or zip against B1. Read-only.",
    )
    validate.add_argument("package", help="a course package folder, or a zip of one")
    validate.add_argument(
        "--dry-run", action="store_true", help="the same read-only check, said aloud"
    )
    validate.add_argument(
        "--check",
        action="store_true",
        help="the same read-only check; exit 1 if it finds errors",
    )
    validate.add_argument("--config", help="YAML file; keys: dry-run, check")
    restore = commands.add_parser(
        "record-restore",
        help="Record the harness's restore report for a build.",
    )
    restore.add_argument(
        "report",
        nargs="?",
        help="restore-<build id>-<version>.json from the harness",
    )
    restore.add_argument(
        "--build-id", help="with --undo: the build to reset, instead of a report"
    )
    restore.add_argument(
        "--mbz", help="the file that was restored; it must be the build's"
    )
    restore.add_argument(
        "--undo",
        action="store_true",
        help="set the build back to not yet restore-tested",
    )
    restore.add_argument(
        "--dry-run",
        action="store_true",
        help="say what would be recorded; write nothing",
    )
    restore.add_argument(
        "--check", action="store_true", help="the same; exit 1 if it cannot be recorded"
    )
    restore.add_argument(
        "--config", help="YAML file; keys: dry-run, check, undo, mbz, build-id"
    )
    return parser


# The options each command can also read from its `--config` file.
_CONFIG_KEYS: dict[str, dict[str, type]] = {
    "validate": {"dry-run": bool, "check": bool},
    "record-restore": {
        "dry-run": bool,
        "check": bool,
        "undo": bool,
        "mbz": str,
        "build-id": str,
    },
}


def _apply_config(arguments: argparse.Namespace) -> None:
    """Fill in from the file what the command line did not give (decision 0020: a flag beats the file)."""
    if arguments.config is None:
        return
    try:
        options = load_options(Path(arguments.config), _CONFIG_KEYS[arguments.command])
    except BadConfig as bad:
        raise _Refused(safe_text(str(bad))) from None
    for key, value in options.items():
        name = key.replace("-", "_")
        if getattr(arguments, name) in (None, False):
            setattr(arguments, name, value)


def _validation_config() -> ValidationConfig:
    """The protected idnumbers a site adds to the two defaults (PRD B1.4)."""
    identifiers = split_idnumbers(os.environ.get(PROTECTED_VARIABLE, ""))
    try:
        return ValidationConfig(protected_idnumbers=identifiers)
    except ConfigError as error:
        raise _Refused(
            messages.CLI_BAD_PROTECTED.format(reason=safe_text(str(error)))
        ) from None


def _read(path: Path, config: ValidationConfig) -> ValidationReport:
    shown = safe_text(str(path))
    try:
        if path.is_dir():
            return validate_package(DirectorySource(path), config=config)
        if path.is_file():
            with tempfile.TemporaryDirectory() as temp:
                return import_zip(path, Path(temp) / "package", config=config)
    except ZipRefused as refused:
        raise _Refused(safe_text(str(refused))) from None
    except OSError as error:
        raise _Refused(
            messages.CLI_UNREADABLE.format(path=shown, reason=type(error).__name__)
        ) from None
    raise _Refused(messages.CLI_NO_SUCH_PATH.format(path=shown))


def _display_name(path: Path) -> str:
    """The course folder's name. A folder just called `package` (the B8 layout) is named by its parent."""
    resolved = path.resolve()
    if path.is_dir() and resolved.name == "package":
        return resolved.parent.name
    return resolved.name


def _report_text(name: str, report: ValidationReport, *, dry_run: bool) -> str:
    lines = [messages.CLI_DRY_RUN] if dry_run else []
    lines.append(messages.CLI_PACKAGE.format(name=safe_text(name)))
    for number, issue in enumerate(report.errors, start=1):
        lines.append(
            messages.CLI_ERROR.format(number=number, message=safe_text(issue.message))
        )
        lines.append(messages.CLI_WHAT_TO_DO.format(hint=safe_text(issue.fix_hint)))
    lines.extend(f"  {safe_text(issue.message)}" for issue in report.not_checked)
    lines.append(messages.CLI_RULES_NOT_RUN)
    count = len(report.errors)
    if count == 0:
        lines.append(messages.CLI_RESULT_CLEAN)
    elif count == 1:
        lines.append(messages.CLI_RESULT_ONE)
    else:
        lines.append(messages.CLI_RESULT_MANY.format(count=count))
    return "\n".join(lines)


def _use_utf8_output() -> None:
    """Course text is often not ASCII, and a Windows console would refuse it."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass  # a stream that cannot change keeps what it has


def _validate(arguments: argparse.Namespace) -> int:
    if arguments.dry_run and arguments.check:
        raise _Refused(messages.CLI_DRY_RUN_AND_CHECK)
    config = _validation_config()
    path = Path(arguments.package)
    report = _read(path, config)
    print(_report_text(_display_name(path), report, dry_run=arguments.dry_run))
    return 0 if report.ok else 1


def _restore_report(path: Path) -> tuple[UUID, RestoreReport]:
    shown = safe_text(str(path))
    try:
        report = RestoreReport.model_validate(json.loads(path.read_bytes()))
        return UUID(report.build_id), report
    except (OSError, ValueError, ValidationError):
        raise _Refused(messages.CLI_RESTORE_BAD_REPORT.format(path=shown)) from None


def _restore_target(
    arguments: argparse.Namespace,
) -> tuple[UUID, RestoreReport | None]:
    """The build to change, and the report to record (None for an undo by build id)."""
    if arguments.build_id is None:
        if arguments.report is None:
            raise _Refused(messages.CLI_RESTORE_NEEDS_REPORT)
        return _restore_report(Path(arguments.report))
    if not arguments.undo or arguments.report is not None:
        raise _Refused(messages.CLI_RESTORE_BUILD_ID_FOR_UNDO)
    try:
        return UUID(arguments.build_id), None
    except ValueError:
        raise _Refused(messages.CLI_RESTORE_BAD_BUILD_ID) from None


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
    except OSError as error:
        raise _Refused(
            messages.CLI_UNREADABLE.format(
                path=safe_text(str(path)), reason=type(error).__name__
            )
        ) from None
    return digest.hexdigest()


def _record_restore(arguments: argparse.Namespace) -> int:
    if arguments.dry_run and arguments.check:
        raise _Refused(messages.CLI_DRY_RUN_AND_CHECK)
    build_id, report = _restore_target(arguments)
    digest = None
    if not arguments.undo:
        if arguments.mbz is None:
            raise _Refused(messages.CLI_RESTORE_NEEDS_FILE)
        digest = _file_digest(Path(arguments.mbz))
    try:
        settings = Settings.from_env(os.environ)
    except SettingsError as error:
        raise _Refused(
            messages.CLI_RESTORE_BAD_SETTING.format(reason=safe_text(str(error)))
        ) from None
    if not settings.database_url:
        raise _Refused(messages.CLI_RESTORE_NO_DATABASE)
    write = not (arguments.dry_run or arguments.check)
    try:
        with writable_connection(
            settings.database_url, timeout_seconds=settings.database_timeout_seconds
        ) as connection:
            changed = record_result(
                connection,
                build_id,
                None if arguments.undo else report,
                digest=digest,
                write=write,
            )
    except NotRecorded as refused:
        print(messages.CLI_RESTORE_REFUSED.format(reason=str(refused)))
        return 1
    except (psycopg.Error, AuditError, OSError):
        # The error's own text can hold the database address.
        raise _Refused(messages.CLI_RESTORE_DATABASE_FAILED) from None
    outcome = "pending" if arguments.undo or report is None else report.outcome
    if not changed:
        text = messages.CLI_RESTORE_UNCHANGED
    else:
        text = messages.CLI_RESTORE_RECORDED if write else messages.CLI_RESTORE_WOULD
    print(text.format(build=build_id, outcome=outcome))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code (OPS-05)."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    _use_utf8_output()
    try:
        parsed = _parser().parse_args(arguments)
        _apply_config(parsed)
        run = {"record-restore": _record_restore, "validate": _validate}
        return run[parsed.command](parsed)
    except _Refused as refused:
        print(str(refused), file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - last resort: a crash must never exit 1 ("problems found")
        print(
            messages.CLI_UNEXPECTED.format(error=type(error).__name__), file=sys.stderr
        )
        return 2

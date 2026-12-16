"""`studio validate <package>`: check a course package folder or zip (PRD FR-S-11, OPS-05).

Read-only: it unpacks a zip into a temporary folder that is removed afterwards, and writes nothing
else. Exit code 0 = no B1 errors, 1 = B1 errors found, 2 = the package could not be read or the
command was wrong. Only the B1 checks run here; the course rules (FR-S-03) are listed as "not
checked" every time, so a clean result is never read as a full check.

`--config` (design CLI table, decision 0020) is not offered yet: the reader for it lives inside
modules/checker, and shared code belongs in libs/, not in a copy. The README says so.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from contracts import ConfigError, ValidationConfig, ValidationReport, validate_package
from contracts.source import DirectorySource

from . import messages
from .package_zip import ZipRefused, import_zip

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
    return parser


def _validation_config() -> ValidationConfig:
    """The protected idnumbers a site adds to the two defaults (PRD B1.4)."""
    raw = os.environ.get(PROTECTED_VARIABLE, "")
    identifiers = [part.strip() for part in raw.split(",") if part.strip()]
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code (OPS-05)."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    _use_utf8_output()
    try:
        if any(a == "--config" or a.startswith("--config=") for a in arguments):
            raise _Refused(messages.CLI_CONFIG_NOT_YET)
        return _validate(_parser().parse_args(arguments))
    except _Refused as refused:
        print(str(refused), file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - last resort: a crash must never exit 1 ("problems found")
        print(
            messages.CLI_UNEXPECTED.format(error=type(error).__name__), file=sys.stderr
        )
        return 2

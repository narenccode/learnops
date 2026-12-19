"""`studio validate <package>` and `studio build <package>` (PRD FR-S-11, OPS-05).

`validate` is read-only: it unpacks a zip into a temporary folder that is removed afterwards, and
writes nothing else. Exit code 0 = no B1 errors, 1 = B1 errors found, 2 = the package could not be
read or the command was wrong. Only the B1 checks run here; the course rules (FR-S-03) are listed as
"not checked" every time, so a clean result is never read as a full check.

`build` checks the package the same way and then builds its `.mbz` with the library the worker uses.
It writes one new file, the one named with `--output`, and never replaces a file. It keeps no build
record, which the guide decided it must (20 December 2026): an open limitation, stated in the README.
`--dry-run` and `--check` build in memory and write nothing.

`import-mbz` turns a Moodle backup into a package folder (FR-S-08) and prints everything it left out or
changed. It writes only into a folder it makes itself, the one named with `--output`; deleting that folder
undoes it. `--dry-run` prints the files it would write, `--check` only the report. Exit code 1 means the
package has problems to fix; it is written all the same.

`record-restore` records the harness's restore report for a build (FR-S-09): see `restore_results.py`.
Exit code 1 means the report cannot be recorded for that build; `--undo` sets the build back to pending.

All of them take `--config <file>` (decision 0020, `cli_config.py`): a flag beats the file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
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
from .backup import BuildRefused, build_mbz
from .backup.course_model import read_course
from .cli_config import BadConfig, load_options
from .config import ConfigError as SettingsError
from .config import Settings, split_idnumbers
from .db import writable_connection
from .package_zip import ZipRefused, import_zip
from .restore_results import NotRecorded, RestoreReport, record_result
from .reverse.archive import Limits as BackupLimits
from .reverse.archive import ReverseRefused
from .reverse.importer import ImportResult, import_mbz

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
    build = commands.add_parser(
        "build",
        help="Build a course package folder or zip into a Moodle backup (.mbz). Writes one new file.",
    )
    build.add_argument("package", help="a course package folder, or a zip of one")
    build.add_argument(
        "--mode",
        choices=("full", "sections-only"),
        default="full",
        help="full is the default; sections-only is not offered here yet",
    )
    build.add_argument(
        "--output", help="the new file to write; an existing file is never replaced"
    )
    build.add_argument(
        "--dry-run",
        action="store_true",
        help="say which sections and activities would be written, and where; write nothing",
    )
    build.add_argument(
        "--check",
        action="store_true",
        help="say whether the package would validate and build; exit 1 if not; write nothing",
    )
    build.add_argument("--config", help="YAML file; keys: dry-run, check, output")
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
    reverse = commands.add_parser(
        "import-mbz",
        help="Turn a Moodle backup (.mbz) into a course package. Writes one new folder.",
    )
    reverse.add_argument("backup", help="a Moodle backup file (.mbz)")
    reverse.add_argument(
        "--output",
        help="the new folder to write; an existing one is never written into",
    )
    reverse.add_argument(
        "--dry-run",
        action="store_true",
        help="print the files that would be written and what is left out; write nothing",
    )
    reverse.add_argument(
        "--check",
        action="store_true",
        help="say whether the backup reads and what is left out; write nothing",
    )
    reverse.add_argument("--config", help="YAML file; keys: dry-run, check, output")
    return parser


# The options each command can also read from its `--config` file.
_CONFIG_KEYS: dict[str, dict[str, type]] = {
    "build": {"dry-run": bool, "check": bool, "output": str},
    "import-mbz": {"dry-run": bool, "check": bool, "output": str},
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
    with tempfile.TemporaryDirectory() as temp:
        return _read_folder(path, config, Path(temp))[1]


def _read_folder(
    path: Path, config: ValidationConfig, scratch: Path
) -> tuple[Path, ValidationReport]:
    """The package folder (a zip is unpacked into `scratch`) and what B1 says about it."""
    shown = safe_text(str(path))
    try:
        if path.is_dir():
            return path, validate_package(DirectorySource(path), config=config)
        if path.is_file():
            folder = scratch / "package"
            return folder, import_zip(path, folder, config=config)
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


def _now() -> int:
    """The Unix time written into the file; a function so a test can fix it."""
    return int(time.time())


def _write_new(path: Path, data: bytes) -> None:
    """Write `data` to a file that does not exist yet; `x` makes the write fail rather than replace one."""
    with path.open("xb") as handle:
        handle.write(data)


def _check_output_place(output: Path) -> None:
    shown = safe_text(str(output))
    if output.exists():
        raise _Refused(messages.CLI_BUILD_OUTPUT_EXISTS.format(path=shown))
    if not output.parent.is_dir():
        raise _Refused(messages.CLI_BUILD_OUTPUT_FOLDER.format(path=shown))


def _problem_lines(name: str, report: ValidationReport) -> list[str]:
    lines = [messages.CLI_PACKAGE.format(name=safe_text(name))]
    for number, issue in enumerate(report.errors, start=1):
        lines.append(
            messages.CLI_ERROR.format(number=number, message=safe_text(issue.message))
        )
        lines.append(messages.CLI_WHAT_TO_DO.format(hint=safe_text(issue.fix_hint)))
    return lines


def _not_built(lines: list[str], count: int) -> int:
    lines.append(
        messages.CLI_BUILD_NOT_BUILT_ONE
        if count == 1
        else messages.CLI_BUILD_NOT_BUILT_MANY.format(count=count)
    )
    print("\n".join(lines))
    return 1


def _plan_lines(
    folder: Path, settings: Settings, config: ValidationConfig
) -> list[str]:
    course = read_course(folder, timezone=settings.build_timezone, config=config)
    lines: list[str] = []
    for section in course.sections:
        lines.append(
            messages.CLI_BUILD_SECTION.format(
                number=section.number, title=safe_text(section.title)
            )
        )
        lines.extend(
            messages.CLI_BUILD_ACTIVITY.format(
                idnumber=safe_text(activity.idnumber), kind=safe_text(activity.kind)
            )
            for activity in section.activities
        )
    return lines


def _build(arguments: argparse.Namespace) -> int:
    if arguments.dry_run and arguments.check:
        raise _Refused(messages.CLI_DRY_RUN_AND_CHECK)
    if arguments.mode != "full":
        raise _Refused(messages.CLI_BUILD_MODE_NOT_YET)
    reading_only = arguments.dry_run or arguments.check
    if arguments.output is None and not reading_only:
        raise _Refused(messages.CLI_BUILD_NEEDS_OUTPUT)
    output = Path(arguments.output) if arguments.output is not None else None
    if output is not None:
        _check_output_place(
            output
        )  # a dry run and a check refuse what a real run would refuse
    try:
        settings = Settings.from_env(os.environ)
    except SettingsError as error:
        raise _Refused(
            messages.CLI_BUILD_BAD_SETTING.format(reason=safe_text(str(error)))
        ) from None
    config = settings.validation_config()
    path = Path(arguments.package)
    with tempfile.TemporaryDirectory() as temp:
        folder, report = _read_folder(path, config, Path(temp))
        name = _display_name(path)
        if not report.ok:
            return _not_built(_problem_lines(name, report), len(report.errors))
        try:
            data = build_mbz(
                folder,
                now=_now(),
                timezone=settings.build_timezone,
                config=config,
            )
            plan = _plan_lines(folder, settings, config) if arguments.dry_run else []
        except BuildRefused as refused:
            lines = [messages.CLI_PACKAGE.format(name=safe_text(name))]
            lines.extend(safe_text(reason) for reason in refused.reasons)
            return _not_built(lines, len(refused.reasons))
    lines = [messages.CLI_BUILD_DRY_RUN] if arguments.dry_run else []
    lines.append(messages.CLI_PACKAGE.format(name=safe_text(name)))
    if arguments.dry_run:
        lines.append(messages.CLI_BUILD_MODE.format(mode=arguments.mode))
        lines.extend(plan)
        lines.append(
            messages.CLI_BUILD_WOULD_WRITE.format(path=safe_text(str(output)))
            if output is not None
            else messages.CLI_BUILD_NO_OUTPUT_YET
        )
    if reading_only or output is None:
        lines.append(messages.CLI_BUILD_RESULT_WOULD_BUILD)
        print("\n".join(lines))
        return 0
    shown = safe_text(str(output))
    try:
        _write_new(output, data)
    except (
        FileExistsError
    ):  # made by someone else since the check above: not ours to remove
        raise _Refused(messages.CLI_BUILD_OUTPUT_EXISTS.format(path=shown)) from None
    except OSError as error:
        output.unlink(missing_ok=True)  # a half-written file is worse than none
        raise _Refused(
            messages.CLI_BUILD_WRITE_FAILED.format(
                path=shown, reason=type(error).__name__
            )
        ) from None
    lines.append(
        messages.CLI_BUILD_RESULT_BUILT.format(
            path=shown, size=len(data), sha=hashlib.sha256(data).hexdigest()
        )
    )
    lines.append(messages.CLI_BUILD_NOT_RESTORED)
    print("\n".join(lines))
    return 0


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


def _write_folder(folder: Path, files: dict[str, str]) -> None:
    """Write the package into a folder this call makes; a half-written one is removed."""
    shown = safe_text(str(folder))
    try:
        folder.mkdir()
    except FileExistsError:
        raise _Refused(messages.CLI_IMPORT_OUTPUT_EXISTS.format(path=shown)) from None
    except OSError:
        raise _Refused(messages.CLI_BUILD_OUTPUT_FOLDER.format(path=shown)) from None
    try:
        for name, text in files.items():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="")
    except OSError as error:
        shutil.rmtree(folder, ignore_errors=True)
        raise _Refused(
            messages.CLI_BUILD_WRITE_FAILED.format(
                path=shown, reason=type(error).__name__
            )
        ) from None


def _import_lines(name: str, result: ImportResult) -> list[str]:
    report = result.report
    lines = [
        messages.CLI_PACKAGE.format(name=safe_text(name)),
        messages.CLI_IMPORT_COUNTS.format(
            sections=report.sections, activities=report.activities
        ),
    ]
    lines.extend(
        messages.CLI_IMPORT_ITEM.format(
            kind=item.kind.replace("_", " "),
            place=safe_text(item.place),
            message=safe_text(item.message),
        )
        for item in report.items
    )
    return lines


def _import(arguments: argparse.Namespace) -> int:
    if arguments.dry_run and arguments.check:
        raise _Refused(messages.CLI_DRY_RUN_AND_CHECK)
    reading_only = arguments.dry_run or arguments.check
    if arguments.output is None and not reading_only:
        raise _Refused(messages.CLI_IMPORT_NEEDS_OUTPUT)
    output = Path(arguments.output) if arguments.output is not None else None
    if output is not None and output.exists():
        shown = safe_text(str(output))
        raise _Refused(messages.CLI_IMPORT_OUTPUT_EXISTS.format(path=shown))
    try:
        settings = Settings.from_env(os.environ)
    except SettingsError as error:
        raise _Refused(
            messages.CLI_BUILD_BAD_SETTING.format(reason=safe_text(str(error)))
        ) from None
    path = Path(arguments.backup)
    if not path.is_file():
        raise _Refused(messages.CLI_NO_SUCH_PATH.format(path=safe_text(str(path))))
    limits = settings.limits()
    try:
        result = import_mbz(
            path,
            timezone=settings.build_timezone,
            config=settings.validation_config(),
            limits=BackupLimits(
                max_unpacked_bytes=limits.max_unzipped_bytes,
                max_entries=limits.max_entries,
            ),
        )
    except ReverseRefused as refused:
        raise _Refused(safe_text(str(refused))) from None
    lines = [messages.CLI_IMPORT_DRY_RUN] if arguments.dry_run else []
    lines.extend(_import_lines(path.name, result))
    if arguments.dry_run:
        lines.extend(
            messages.CLI_IMPORT_FILE.format(path=safe_text(name))
            for name in result.files
        )
    if not reading_only and output is not None:
        _write_folder(output, result.files)
        lines.append(messages.CLI_IMPORT_WRITTEN.format(path=safe_text(str(output))))
    lines.append(
        messages.CLI_IMPORT_CLEAN if result.ok else messages.CLI_IMPORT_PROBLEMS
    )
    print("\n".join(lines))
    return 0 if result.ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code (OPS-05)."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    _use_utf8_output()
    try:
        parsed = _parser().parse_args(arguments)
        _apply_config(parsed)
        run = {
            "build": _build,
            "import-mbz": _import,
            "record-restore": _record_restore,
            "validate": _validate,
        }
        return run[parsed.command](parsed)
    except _Refused as refused:
        print(str(refused), file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - last resort: a crash must never exit 1 ("problems found")
        print(
            messages.CLI_UNEXPECTED.format(error=type(error).__name__), file=sys.stderr
        )
        return 2

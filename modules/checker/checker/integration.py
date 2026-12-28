"""The integration harness, version 1: `checker integration` (FR-C-08, design 6.2 and 6.3).

    checker integration --backup <file.mbz> [--build-id <id>] [--expectations <file>] [--dry-run | --check]
    checker integration --undo <run-id> [--check]

One run restores the sample backup into a new empty course, enrols the learner and mentor test
accounts, runs the role tests on it and writes one report. Stages that cannot run in this release
are listed as "not run", never left out. The Video and Grading smoke tests run when their
command is set (`smoke.py`). Every course is written to the run record before it is
made, and `--undo` deletes only courses in that record whose short name the harness gave.

With `--build-id <id>` the backup is one that Course Studio built (design 12 item 40). The check stage
then reads that backup, the build stage reports whether it restored, and the run folder gets
`restore-<id>-5.3.json` with `build_id`, `moodle_version`, `outcome` and `message`.
"""

import datetime
import json
import os
import re
import secrets
import shutil
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from . import messages, roles, smoke
from .accounts import ACCOUNTS, lab_address
from .config import ConfigValue, repository_root
from .errors import UsageError
from .expectations import Expectations, load_expectations
from .roles import RoleBrowser, site_answers

if (
    TYPE_CHECKING
):  # the report needs libs/ on the import path; --check and --undo do not
    from .report import Report

EXIT_OK = 0
EXIT_PROBLEMS = 1
RUNS_FOLDER = "integration"
RUN_ID = re.compile(r"integration-\d{8}T\d{6}Z-[0-9a-f]{6}")
COURSE_PREFIX = "TMP-R1-h-"
TIMEOUT_VARIABLE = "CHECKER_HARNESS_TIMEOUT_SECONDS"
DEFAULT_TIMEOUT = 1800
SAMPLE_EXPECTATIONS = (
    Path(__file__).resolve().parents[1] / "expectations" / "b8-2-sample-course.yaml"
)
# The sample course that the check stage reads. It is committed test data, so this stage needs no lab.
SAMPLE_PACKAGE = (
    repository_root(__file__) / "testdata" / "b8-2-sample-course" / "package"
)
# The course role each test account gets, as Moodle names it. The non-member is never enrolled.
ENROLMENTS = (("learner", "Student"), ("mentor", "Teacher"))
PASS, FAIL, NOT_RUN = "pass", "fail", "not run"
BUILD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MOODLE_VERSION = "5.3"


class StepFailed(Exception):
    """A browser step failed. The text names the step and error class, never the address."""

    def __init__(
        self, reason: str, screenshot: bytes | None = None, controls: str = ""
    ) -> None:
        super().__init__(reason)
        self.screenshot = screenshot
        self.controls = controls


class RestoreRejected(StepFailed):
    """Moodle itself refused the backup: its own error page was on the screen.

    Only this, never a timeout or a missing control, lets the build be reported `failed`.
    """


class HarnessSite(RoleBrowser, Protocol):
    def require_admin(self) -> None: ...

    def restore(self, backup: Path, shortname: str) -> int:
        """Restore into a new course with this short name; return the course id."""

    def enrol(self, course_id: int, email: str, role_name: str) -> None: ...

    def prepare(self, accounts: Mapping[str, tuple[str, str]]) -> None: ...

    def find_course(self, shortname: str) -> int | None: ...

    def delete_course(self, course_id: int, shortname: str) -> None: ...


@dataclass
class Stage:
    name: str
    status: str
    detail: str = ""


def open_site(address: str, timeout_seconds: int) -> HarnessSite:
    # Imported here so that the tests and --dry-run need no browser.
    from .harness_browser import HarnessBrowser

    return HarnessBrowser(address, timeout_seconds=timeout_seconds)


def check_sample() -> "Report":
    # Imported here: it needs libs/ on the import path, which --check and --undo do not.
    from .check import package_report

    return package_report(SAMPLE_PACKAGE)


def check_build(backup: Path) -> tuple["Report | None", str]:
    """The report of a backup that Studio built, or the reason it could not be read."""
    from .check import backup_report

    return backup_report(backup)


def run_command(settings: Mapping[str, ConfigValue]) -> int:
    if "undo" in settings:
        return _undo(str(settings["undo"]), check=bool(settings.get("check")))
    if settings.get("check"):
        return _check()
    backup = Path(str(settings.get("backup") or ""))
    if not settings.get("backup") or not backup.is_file():
        raise UsageError(messages.INTEGRATION_NO_BACKUP)
    expectations = load_expectations(
        Path(str(settings.get("expectations") or SAMPLE_EXPECTATIONS))
    )
    address = lab_address()
    accounts = roles.recorded_accounts()
    root = roles.artefact_root()
    timeout = _timeout()
    build_id = _build_id(settings.get("build-id"))
    # Offline, so a wrong setting stops before any sign-in.
    checked, unreadable = check_build(backup) if build_id else (check_sample(), "")
    site = open_site(address, timeout)
    try:
        # Signed in before anything is recorded: an abandoned sign-in leaves nothing behind.
        site.require_admin()
        return _run(
            site, backup, expectations, accounts, root, (checked, unreadable), build_id
        )
    finally:
        site.close()


def _build_id(value: ConfigValue | None) -> str:
    if value is None:
        return ""
    text = str(value)
    if not BUILD_ID.fullmatch(text):
        raise UsageError(messages.INTEGRATION_BAD_BUILD_ID)
    return text


def _timeout() -> int:
    text = os.environ.get(TIMEOUT_VARIABLE, "")
    if not text:
        return DEFAULT_TIMEOUT
    if not text.isdigit() or not int(text):
        raise UsageError(messages.INTEGRATION_BAD_TIMEOUT.format(name=TIMEOUT_VARIABLE))
    return int(text)


def _new_id() -> str:
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def _run(
    site: HarnessSite,
    backup: Path,
    expectations: Expectations,
    accounts: Mapping[str, tuple[str, str]],
    root: Path,
    checked: tuple["Report | None", str],
    build_id: str = "",
) -> int:
    unique = _new_id()
    run_id, shortname = f"integration-{unique}", COURSE_PREFIX + unique
    folder = root / RUNS_FOLDER / run_id
    folder.mkdir(parents=True, mode=0o700)
    entry: dict[str, Any] = {"shortname": shortname, "id": None, "deleted": False}
    record: dict[str, Any] = {"run_id": run_id, "courses": [entry], "role_run": None}
    _save(folder, record)  # before Moodle is asked, so --undo knows what to look for

    stages = [
        Stage("build", NOT_RUN, messages.STAGE_BUILD),
        _check_stage(folder, *checked, subject=_subject(build_id)),
    ]
    todo = ["restore", "enrol", "role tests"]
    rejected = False
    try:
        entry["id"] = course_id = site.restore(backup, shortname)
        _save(folder, record)
        stages.append(
            Stage(todo.pop(0), PASS, messages.STAGE_COURSE.format(name=shortname))
        )
        for role, role_name in ENROLMENTS:
            account = next(a for a in ACCOUNTS if a.role == role)
            site.enrol(course_id, account.email, role_name)
        stages.append(Stage(todo.pop(0), PASS, messages.STAGE_ENROLLED))
        site.prepare(accounts)
        role_folder = roles.new_run_folder()
        record["role_run"] = role_folder.name
        _save(folder, record)
        code = roles.run_and_report(site, expectations, shortname, role_folder)
        detail = messages.STAGE_ROLE_RUN.format(run=role_folder.name)
        stages.append(Stage(todo.pop(0), PASS if code == EXIT_OK else FAIL, detail))
    except (StepFailed, UsageError) as error:
        failed = todo.pop(0)
        rejected = isinstance(error, RestoreRejected)
        detail = str(error)
        shot = getattr(error, "screenshot", None)
        if shot:
            (folder / "failure.png").write_bytes(shot)
            detail += " " + messages.STAGE_SCREENSHOT
        controls = getattr(error, "controls", "")
        if controls:
            (folder / "failure-controls.txt").write_text(controls, encoding="utf-8")
        stages.append(Stage(failed, FAIL, detail))
        stages += [
            Stage(name, NOT_RUN, messages.STAGE_AFTER_FAILURE.format(name=failed))
            for name in todo
        ]
    if build_id:
        stages[0] = _build_stage(folder, build_id, stages, rejected)
    for test in (smoke.GRADING, smoke.VIDEO):
        status, detail = smoke.run_stage(
            test, folder, course_id=entry["id"], timeout=_timeout()
        )
        stages.append(Stage(f"{test.name} smoke test", status, detail))
    return _report(folder, run_id, stages)


def _build_stage(
    folder: Path, build_id: str, stages: list[Stage], rejected: bool = False
) -> Stage:
    """A Studio build is good only when it restores (design 5, module rule 1).

    The result goes to a file that Studio's own command reads; the harness never opens Studio's database.
    A result is written only when the restore passed (`passed`) or Moodle itself rejected the backup
    (`failed`). A harness fault (a timeout, a missing control, no course id) writes no file, so the
    build stays pending and a good build is never marked failed because of the harness.
    """
    restore = next(s for s in stages if s.name == "restore")
    passed = restore.status == PASS
    if not passed and not rejected:
        return Stage("build", FAIL, messages.STAGE_BUILD_UNDECIDED)
    name = f"restore-{build_id}-{MOODLE_VERSION}.json"
    saved = {
        "build_id": build_id,
        "moodle_version": MOODLE_VERSION,
        "outcome": "passed" if passed else "failed",
        "message": restore.detail,
    }
    (folder / name).write_text(json.dumps(saved, indent=2), encoding="utf-8")
    if passed:
        return Stage("build", PASS, messages.STAGE_BUILD_RESTORED.format(file=name))
    return Stage("build", FAIL, messages.STAGE_BUILD_FAILED.format(file=name))


def _subject(build_id: str) -> str:
    return messages.STAGE_CHECK_BUILD if build_id else messages.STAGE_CHECK_SAMPLE


def _check_stage(
    folder: Path,
    report: "Report | None",
    unreadable: str = "",
    subject: str = messages.STAGE_CHECK_SAMPLE,
) -> Stage:
    """An error finding fails the stage; what was not checked is counted, never hidden."""
    from .report import to_json

    if report is None:
        return Stage("check", FAIL, unreadable)

    saved = json.dumps(to_json(report), indent=2, ensure_ascii=False)
    (folder / "check.json").write_text(saved, encoding="utf-8")
    detail = messages.STAGE_CHECK.format(
        subject=subject,
        errors=len(report.of("error")),
        warnings=len(report.of("warning")),
        not_checked=len(report.not_checked),
    )
    return Stage("check", FAIL if report.exit_code else PASS, detail)


def _report(folder: Path, run_id: str, stages: list[Stage]) -> int:
    result = FAIL if any(s.status == FAIL for s in stages) else PASS
    saved = {
        "run_id": run_id,
        "site": "moodle53",
        "moodle_version": "5.3",
        "result": result,
        "stages": [asdict(s) for s in stages],
    }
    (folder / "report.json").write_text(json.dumps(saved, indent=2), encoding="utf-8")
    lines = [messages.INTEGRATION_TITLE.format(run_id=run_id)]
    lines += [
        messages.INTEGRATION_STAGE.format(name=s.name, status=s.status, detail=s.detail)
        for s in stages
    ]
    lines.append(messages.INTEGRATION_RESULT.format(result=result, run_id=run_id))
    text = "\n".join(lines)
    (folder / "report.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    return EXIT_OK if result == PASS else EXIT_PROBLEMS


def _save(folder: Path, record: Mapping[str, Any]) -> None:
    temporary = folder / "run.json.tmp"
    temporary.write_text(json.dumps(record, indent=2), encoding="utf-8")
    os.replace(temporary, folder / "run.json")


def _load(folder: Path) -> dict[str, Any]:
    try:
        record = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        for entry in record["courses"]:
            known = isinstance(entry["id"], int) or entry["id"] is None
            # A record that names any other course is not obeyed.
            if not (known and entry["shortname"].startswith(COURSE_PREFIX)):
                raise ValueError
        return dict(record)
    except Exception:
        raise UsageError(
            messages.INTEGRATION_BAD_RECORD.format(path=folder / "run.json")
        ) from None


def _check() -> int:
    address = lab_address()
    status = EXIT_OK
    if site_answers(address):
        print(messages.ROLES_CHECK_SITE_OK)
    else:
        print(messages.ROLES_CHECK_SITE_DOWN)
        status = EXIT_PROBLEMS
    for folder in sorted((roles.artefact_root() / RUNS_FOLDER).glob("integration-*")):
        for entry in _load(folder)["courses"]:
            if not entry["deleted"]:
                print(
                    messages.INTEGRATION_LEFT.format(
                        name=entry["shortname"], run_id=folder.name
                    )
                )
                status = EXIT_PROBLEMS
    return status


def _undo(run_id: str, *, check: bool) -> int:
    if not RUN_ID.fullmatch(run_id):
        raise UsageError(messages.INTEGRATION_BAD_ID)
    folder = roles.artefact_root() / RUNS_FOLDER / run_id
    if check:
        text = messages.RUNS_STILL if folder.exists() else messages.RUNS_GONE
        print(text.format(run_id=run_id))
        return EXIT_PROBLEMS if folder.exists() else EXIT_OK
    if not folder.is_dir():
        raise UsageError(messages.RUNS_NONE.format(run_id=run_id))
    record = _load(folder)
    left = [c for c in record["courses"] if not c["deleted"]]
    if left:
        site = open_site(lab_address(), _timeout())
        try:
            site.require_admin()
            for entry in left:
                _delete(site, entry)
                _save(folder, record)
        finally:
            site.close()
    if not all(c["deleted"] for c in record["courses"]):
        return EXIT_PROBLEMS
    role_run = record.get("role_run")
    if isinstance(role_run, str) and roles.RUN_ID.fullmatch(role_run):
        shutil.rmtree(
            roles.artefact_root() / roles.RUNS_FOLDER / role_run, ignore_errors=True
        )
    shutil.rmtree(folder)
    print(messages.RUNS_DELETED.format(run_id=run_id))
    return EXIT_OK


def _delete(site: HarnessSite, entry: dict[str, Any]) -> None:
    name = entry["shortname"]
    try:
        course_id = entry["id"] or site.find_course(name)
        if course_id is None:
            print(messages.INTEGRATION_NOT_FOUND.format(name=name))
        else:
            site.delete_course(course_id, name)
            print(messages.INTEGRATION_DELETED.format(name=name))
        entry["deleted"] = True
    except StepFailed as error:
        print(messages.INTEGRATION_BY_HAND.format(name=name, reason=error))

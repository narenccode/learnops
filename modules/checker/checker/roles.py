"""Role tests: five roles on the screen sizes of PRD UI-02, against the lab Moodle (FR-C-06).

    checker roles --expectations <file> [--course <shortname>] [--dry-run | --check]
    checker runs delete <run-id>

The browser sits behind `RoleBrowser`, so the matrix, the retry and the report are tested without
Moodle. A run only reads pages: nothing is submitted, created or changed on the lab. Screenshots
of failures and `results.json` go to `CHECKER_ARTEFACT_DIR`, never into the repository; neither
holds the lab address or a password.
"""

import datetime
import json
import os
import re
import secrets
import shutil
import urllib.request
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from . import lab_tls, messages
from .accounts import ACCOUNTS, REPOSITORY, lab_address, read_record, record_path
from .config import ConfigValue
from .errors import UsageError
from .expectations import ROLES, Cell, Expectations, load_expectations

EXIT_OK = 0
EXIT_PROBLEMS = 1
ARTEFACT_VARIABLE = "CHECKER_ARTEFACT_DIR"
RUNS_FOLDER = "role-runs"
RUN_ID = re.compile(r"roles-\d{8}T\d{6}Z-[0-9a-f]{6}")
ATTEMPTS = 2  # one automatic retry (module rule 5), then fail
PASS, FAIL, ERROR = "pass", "fail", "error"


@dataclass(frozen=True)
class Profile:
    name: str
    screen: str  # the group of the expectations file (phone, laptop, half-screen)
    width: int
    height: int
    scale: float

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")


# 125 % and 150 % browser zoom show the page as a smaller window with larger pixels, so they are
# the laptop size divided by the zoom, at that device scale.
PROFILES = (
    Profile("phone", "phone", 375, 812, 1.0),
    Profile("laptop 100%", "laptop", 1366, 768, 1.0),
    Profile("laptop 125%", "laptop", 1093, 614, 1.25),
    Profile("laptop 150%", "laptop", 911, 512, 1.5),
    Profile("half-screen", "half-screen", 683, 768, 1.0),
)


@dataclass(frozen=True)
class PageView:
    visible: str  # what a person sees
    full: str  # all text in the page, collapsed menus included (not scripts)
    screenshot: bytes


class ViewFailed(Exception):
    """A browser step failed. `reason` names the step and the error class, never the address."""

    def __init__(self, reason: str, screenshot: bytes | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.screenshot = screenshot


class RoleBrowser(Protocol):
    def view(self, role: str, profile: Profile, course: str) -> PageView: ...

    def close(self) -> None: ...


@dataclass
class CellResult:
    role: str
    profile: str
    status: str
    problems: list[str]
    attempts: int
    screenshot: str | None = None


def open_browser(address: str, accounts: Mapping[str, tuple[str, str]]) -> RoleBrowser:
    # Imported here so that the tests and --dry-run need no browser.
    from .role_browser import RoleSite

    site = RoleSite(address)
    try:
        site.prepare(accounts)
    except BaseException:
        site.close()
        raise
    return site


def run_command(settings: Mapping[str, ConfigValue]) -> int:
    expectations = load_expectations(Path(str(settings["expectations"])))
    course = str(settings.get("course") or expectations.course)
    if settings.get("check"):
        return _check()
    address = lab_address()
    accounts = _recorded_accounts()
    folder = _new_run_folder()
    browser = open_browser(address, accounts)
    try:
        return _run_and_report(browser, expectations, course, folder)
    finally:
        browser.close()


def _recorded_accounts() -> dict[str, tuple[str, str]]:
    record = read_record(record_path())
    found: dict[str, tuple[str, str]] = {}
    for account in ACCOUNTS:
        entry = record.get(account.role)
        if not entry:
            raise UsageError(messages.ROLES_NO_ACCOUNT.format(name=account.username))
        found[account.role] = (account.username, entry["password"])
    return found


def _artefact_root() -> Path:
    text = os.environ.get(ARTEFACT_VARIABLE, "")
    if not text:
        raise UsageError(messages.ACCOUNTS_NO_VARIABLE.format(name=ARTEFACT_VARIABLE))
    path = Path(text).expanduser().resolve()
    if path.is_relative_to(REPOSITORY):
        raise UsageError(
            messages.ROLES_ARTEFACT_IN_REPOSITORY.format(name=ARTEFACT_VARIABLE)
        )
    return path


def _new_run_folder() -> Path:
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = _artefact_root() / RUNS_FOLDER / f"roles-{stamp}-{secrets.token_hex(3)}"
    folder.mkdir(parents=True, mode=0o700)
    return folder


def _run_and_report(
    browser: RoleBrowser, expectations: Expectations, course: str, folder: Path
) -> int:
    cells, fulls = [], []
    for role in ROLES:
        for profile in PROFILES:
            cell, seen = _test_cell(
                browser, role, profile, expectations.cells[role, profile.screen], course
            )
            cells.append(cell)
            fulls.extend(seen)
    all_forbidden = {t for c in expectations.cells.values() for t in c.must_not_see}
    not_proven = sorted(t for t in all_forbidden if not any(t in f for f in fulls))
    return _report(folder, course, cells, not_proven)


def _test_cell(
    browser: RoleBrowser, role: str, profile: Profile, cell: Cell, course: str
) -> tuple[tuple[CellResult, bytes | None], list[str]]:
    seen: list[str] = []
    status, problems, shot = FAIL, [], None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            view = browser.view(role, profile, course)
        except ViewFailed as failure:
            status, problems, shot = ERROR, [failure.reason], failure.screenshot
            continue
        seen.append(view.full)
        problems = _problems(cell, view)
        status, shot = (PASS if not problems else FAIL), view.screenshot
        if not problems:
            break
    result = CellResult(role, profile.name, status, problems, attempt)
    return (result, None if status == PASS else shot), seen


def _problems(cell: Cell, view: PageView) -> list[str]:
    missing = [
        messages.ROLES_MUST_SEE.format(text=t)
        for t in cell.must_see
        if t not in view.visible
    ]
    present = [
        messages.ROLES_MUST_NOT.format(text=t)
        for t in cell.must_not_see
        if t in view.full
    ]
    return missing + present


def _report(
    folder: Path,
    course: str,
    cells: list[tuple[CellResult, bytes | None]],
    not_proven: list[str],
) -> int:
    results = []
    for cell, shot in cells:
        if shot is not None:
            cell.screenshot = f"{cell.role}-{_slug(cell.profile)}.png"
            (folder / cell.screenshot).write_bytes(shot)
        results.append(cell)
    saved = {
        "run_id": folder.name,
        "site": "moodle53",
        "moodle_version": "5.3",
        "course": course,
        "matrix": [asdict(c) for c in results],
        "not_proven": not_proven,
    }
    (folder / "results.json").write_text(json.dumps(saved, indent=2), encoding="utf-8")
    return _print(folder.name, course, results, not_proven)


def _slug(name: str) -> str:
    return next(p.slug for p in PROFILES if p.name == name)


def _print(
    run_id: str, course: str, results: list[CellResult], not_proven: list[str]
) -> int:
    marks = {
        PASS: messages.ROLES_PASS,
        FAIL: messages.ROLES_FAIL,
        ERROR: messages.ROLES_ERROR,
    }
    print(messages.ROLES_TITLE.format(course=course))
    width = max(len(p.name) for p in PROFILES) + 2
    head = "".join(p.name.ljust(width) for p in PROFILES)
    print(f"{'':14}{head}")
    for role in ROLES:
        row = [c for c in results if c.role == role]
        print(f"{role:14}" + "".join(marks[c.status].ljust(width) for c in row))
    for cell in results:
        for problem in cell.problems:
            print(
                messages.ROLES_PROBLEM.format(
                    role=cell.role, profile=cell.profile, problem=problem
                )
            )
    for text in not_proven:
        print(messages.ROLES_NOT_PROVEN.format(text=text))
    count = {s: sum(1 for c in results if c.status == s) for s in (PASS, FAIL, ERROR)}
    print(
        messages.ROLES_SUMMARY.format(
            total=len(results),
            passed=count[PASS],
            failed=count[FAIL],
            errors=count[ERROR],
            unproven=len(not_proven),
            run_id=run_id,
        )
    )
    clean = not (count[FAIL] or count[ERROR] or not_proven)
    return EXIT_OK if clean else EXIT_PROBLEMS


def site_answers(address: str) -> bool:
    """Whether the lab's login page answers. No browser, no sign-in."""
    try:
        request = urllib.request.Request(address.rstrip("/") + "/login/index.php")
        with urllib.request.urlopen(  # noqa: S310
            request, timeout=10, context=lab_tls.ssl_context()
        ) as answer:
            return bool(200 <= answer.status < 300)
    except UsageError:  # a wrong CA file: say so, do not call it a silent site
        raise
    except Exception:
        return False


def _check() -> int:
    address = lab_address()
    record = read_record(record_path())
    status = EXIT_OK
    for account in ACCOUNTS:
        recorded = bool(record.get(account.role))
        text = (
            messages.ROLES_CHECK_RECORDED if recorded else messages.ROLES_CHECK_MISSING
        )
        print(text.format(name=account.username))
        status = status if recorded else EXIT_PROBLEMS
    if site_answers(address):
        print(messages.ROLES_CHECK_SITE_OK)
    else:
        print(messages.ROLES_CHECK_SITE_DOWN)
        status = EXIT_PROBLEMS
    print(messages.ROLES_CHECK_NOTE)
    return status


def delete_command(settings: Mapping[str, ConfigValue]) -> int:
    run_id = str(settings["run-id"])
    if not RUN_ID.fullmatch(run_id):
        raise UsageError(messages.RUNS_BAD_ID)
    folder = _artefact_root() / RUNS_FOLDER / run_id
    if settings.get("check"):
        print(
            (messages.RUNS_STILL if folder.exists() else messages.RUNS_GONE).format(
                run_id=run_id
            )
        )
        return EXIT_PROBLEMS if folder.exists() else EXIT_OK
    if not folder.is_dir():
        raise UsageError(messages.RUNS_NONE.format(run_id=run_id))
    shutil.rmtree(folder)
    print(messages.RUNS_DELETED.format(run_id=run_id))
    return EXIT_OK

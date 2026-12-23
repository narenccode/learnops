"""The fixed test accounts of the role tests (FR-C-06, PRD C2.5; design §6.3).

    python -m checker.accounts [--dry-run | --check] [--remove] [--config <file>]

A visitor needs no account and the administrator is the person at the keyboard, so three accounts
are made. The record file is both the passwords the role tests read and the proof of what may be
removed: an account is deleted only if the password this script generated for it still signs in.
The lab address and the passwords are never printed.
"""

import argparse
import os
import secrets
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import yaml

from . import messages
from .config import ConfigValue, load_config, repository_root
from .errors import UsageError

EXIT_OK = 0
EXIT_PROBLEMS = 1
EXIT_ERROR = 2
MODES = ("dry-run", "check", "remove")
URL_VARIABLE = "CHECKER_MOODLE53_URL"
FILE_VARIABLE = "CHECKER_TEST_ACCOUNTS_FILE"
REPOSITORY = repository_root(__file__)


@dataclass(frozen=True)
class Account:
    role: str  # the role names of the role-expectations file (design §6.5)
    last_name: str

    @property
    def username(self) -> str:
        return f"learnops-test-{self.last_name.lower()}"

    @property
    def first_name(self) -> str:
        return "LearnOps Test"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def email(self) -> str:
        # .invalid can never be delivered to, so Moodle cannot mail a real person.
        return f"{self.username}@example.invalid"


ACCOUNTS = (
    Account("learner", "Learner"),
    Account("mentor", "Mentor"),
    Account("non_member", "Nonmember"),
)

Record = dict[str, dict[str, str]]


class Site(Protocol):
    def sign_in(self, username: str, password: str) -> int | None:
        """The user id after signing in, or None when Moodle refuses."""

    def require_admin(self) -> None:
        """Have the administrator signed in, or raise."""

    def create_user(self, account: Account, password: str) -> bool:
        """Make the user as the administrator; False when the username is taken."""

    def delete_user(self, user_id: int, full_name: str) -> None: ...

    def close(self) -> None: ...


def open_site(address: str) -> Site:
    # Imported here so that --dry-run and the tests of this file need no browser.
    from .moodle_browser import BrowserSite

    return BrowserSite(address)


def new_password() -> str:
    # The fixed part satisfies Moodle's default policy (upper, lower, digit, symbol).
    return f"Lo9-{secrets.token_urlsafe(18)}"


def read_record(path: Path) -> Record:
    if not path.exists():
        return {}
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        entries = dict(loaded["accounts"])
        for account in ACCOUNTS:
            entry = entries.get(account.role)
            if entry is not None and (
                entry["username"] != account.username
                or not isinstance(entry["password"], str)
            ):
                raise ValueError
    except Exception:
        # The parser's own message can quote a password.
        raise UsageError(messages.ACCOUNTS_BAD_RECORD.format(path=path)) from None
    return entries


def write_record(path: Path, record: Record) -> None:
    if not record:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        yaml.safe_dump({"accounts": record}, stream)
    os.replace(temporary, path)


def record_path() -> Path:
    text = os.environ.get(FILE_VARIABLE, "")
    if not text:
        raise UsageError(messages.ACCOUNTS_NO_VARIABLE.format(name=FILE_VARIABLE))
    path = Path(text).expanduser().resolve()
    if path.is_relative_to(REPOSITORY):
        raise UsageError(messages.ACCOUNTS_IN_REPOSITORY.format(name=FILE_VARIABLE))
    return path


def lab_address() -> str:
    address = os.environ.get(URL_VARIABLE, "")
    parts = urlsplit(address)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise UsageError(messages.ACCOUNTS_BAD_ADDRESS.format(name=URL_VARIABLE))
    if parts.scheme == "http":
        print(messages.ACCOUNTS_PLAIN_HTTP)
    return address


def create(site: Site, path: Path) -> int:
    record = read_record(path)
    for account in ACCOUNTS:
        entry = record.get(account.role)
        if entry and site.sign_in(account.username, entry["password"]) is not None:
            print(messages.ACCOUNTS_PRESENT.format(name=account.username))
            continue
        password = entry["password"] if entry else new_password()
        # Before the record is written: a failed or abandoned sign-in must leave no entry.
        site.require_admin()
        if not entry:
            # Recorded before Moodle is asked: a crash must not leave an account nobody can remove.
            record[account.role] = {"username": account.username, "password": password}
            write_record(path, record)
        if not site.create_user(account, password):
            if not entry:
                del record[account.role]
                write_record(path, record)
                raise UsageError(
                    messages.ACCOUNTS_FOREIGN.format(name=account.username)
                )
            raise UsageError(messages.ACCOUNTS_CHANGED.format(name=account.username))
        if site.sign_in(account.username, password) is None:
            raise UsageError(messages.ACCOUNTS_NO_SIGN_IN.format(name=account.username))
        print(messages.ACCOUNTS_CREATED.format(name=account.username))
    return EXIT_OK


def check(site: Site, path: Path) -> int:
    record = read_record(path)
    status = EXIT_OK
    for account in ACCOUNTS:
        entry = record.get(account.role)
        if entry and site.sign_in(account.username, entry["password"]) is not None:
            print(messages.ACCOUNTS_READY.format(name=account.username))
        else:
            print(messages.ACCOUNTS_MISSING.format(name=account.username))
            status = EXIT_PROBLEMS
    return status


def remove(site: Site, path: Path) -> int:
    record = read_record(path)
    status = EXIT_OK
    for account in ACCOUNTS:
        entry = record.get(account.role)
        if not entry:
            continue
        user_id = site.sign_in(account.username, entry["password"])
        if user_id is None:
            print(messages.ACCOUNTS_LEFT.format(name=account.username, path=path))
            status = EXIT_PROBLEMS
            continue
        site.delete_user(user_id, account.full_name)
        if site.sign_in(account.username, entry["password"]) is not None:
            raise UsageError(messages.ACCOUNTS_NOT_GONE.format(name=account.username))
        del record[account.role]
        write_record(path, record)
        print(messages.ACCOUNTS_REMOVED.format(name=account.username))
    return status


def _modes(argv: Sequence[str] | None) -> dict[str, ConfigValue]:
    parser = argparse.ArgumentParser(
        prog="checker.accounts",
        description=messages.ACCOUNTS_HELP,
        allow_abbrev=False,
    )
    parser.add_argument("--dry-run", action="store_true", help=messages.HELP_DRY_RUN)
    parser.add_argument("--check", action="store_true", help=messages.HELP_CHECK)
    parser.add_argument(
        "--remove", action="store_true", help=messages.ACCOUNTS_HELP_REMOVE
    )
    parser.add_argument("--config", type=Path, help=messages.HELP_CONFIG)
    arguments = parser.parse_args(argv)
    modes: dict[str, ConfigValue] = {}
    if arguments.config is not None:
        modes = load_config(arguments.config, {mode: bool for mode in MODES})
    for mode in MODES:
        if getattr(arguments, mode.replace("-", "_")):
            modes[mode] = True
    if modes.get("dry-run") and modes.get("check"):
        raise UsageError(messages.ERR_BOTH_MODES)
    return modes


def _run(modes: dict[str, ConfigValue]) -> int:
    removing = bool(modes.get("remove"))
    if modes.get("dry-run"):
        record = read_record(record_path()) if removing else {}
        chosen = [a for a in ACCOUNTS if not removing or a.role in record]
        plan = (
            messages.ACCOUNTS_PLAN_REMOVE if removing else messages.ACCOUNTS_PLAN_CREATE
        )
        names = ", ".join(a.username for a in chosen) or messages.ACCOUNTS_NONE
        print(plan.format(names=names))
        return EXIT_OK
    path = record_path()
    if removing and modes.get("check"):
        left = read_record(path)
        print(messages.ACCOUNTS_RECORDED.format(count=len(left)))
        return EXIT_PROBLEMS if left else EXIT_OK
    site = open_site(lab_address())
    try:
        if removing:
            return remove(site, path)
        return check(site, path) if modes.get("check") else create(site, path)
    finally:
        site.close()


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return _run(_modes(argv))
    except UsageError as error:
        text = str(error)
    except KeyboardInterrupt:
        text = messages.ACCOUNTS_STOPPED
    except Exception as error:
        # A browser error quotes the lab address, so only the class name is shown.
        text = messages.ERR_UNEXPECTED.format(kind=type(error).__name__)
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())

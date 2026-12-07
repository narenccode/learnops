"""The command line (PRD OPS-05): `up`, `down <area>`, `status`; each with --dry-run, --check and
--config. Exit 0 = done, 2 = error. With --check: 0 = nothing left to do (`down <area>`: nothing of
that area is applied), 1 = something is."""

import argparse
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from . import messages
from .config import load_switches
from .discovery import discover
from .postgres import open_store
from .runner import Migration, MigrationError, Store, down, newest, pending, up

URL_VARIABLE = "DATABASE_URL"
CHECKOUT = Path(__file__).resolve().parents[2]
MODES = ("dry-run", "check")
OPTION_NAME = re.compile(r"--[a-z][a-z-]*(=|$)")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=CHECKOUT, help=messages.HELP_ROOT)
    common.add_argument(
        "--dry-run", dest="dry-run", action="store_true", help=messages.HELP_DRY_RUN
    )
    common.add_argument("--check", action="store_true", help=messages.HELP_CHECK)
    common.add_argument("--config", type=Path, help=messages.HELP_CONFIG)
    parser = argparse.ArgumentParser(
        prog="db_migrate", description=messages.PROGRAM_HELP, allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("up", messages.HELP_UP),
        ("down", messages.HELP_DOWN),
        ("status", messages.HELP_STATUS),
    ):
        command = commands.add_parser(
            name, help=text, parents=[common], allow_abbrev=False
        )
        if name == "down":
            # Named on the command line on purpose: a revert deletes data.
            command.add_argument("area", help=messages.HELP_AREA)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments, unknown = parser.parse_known_args(argv)
    if unknown:
        # argparse would print them whole, and a value can be a database address.
        names = [text.split("=", 1)[0] for text in unknown if OPTION_NAME.match(text)]
        parser.error(
            messages.ERR_UNKNOWN_ARGUMENTS.format(
                count=len(unknown), names=", ".join(names) or messages.NO_NAMES
            )
        )
    try:
        return _run(arguments)
    except MigrationError as error:
        text = str(error)
    except Exception as error:
        # Only the class name: a driver's error text can hold the database address.
        text = messages.ERR_UNEXPECTED.format(kind=type(error).__name__)
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return 2


def _run(arguments: argparse.Namespace) -> int:
    modes = _modes(arguments)
    migrations = discover(arguments.root)
    url = os.environ.get(URL_VARIABLE, "").strip()
    if not url:
        raise MigrationError(messages.ERR_NO_URL)
    read_only = modes["dry-run"] or modes["check"] or arguments.command == "status"
    with open_store(url, write=not read_only) as store:
        if modes["check"]:
            if arguments.command == "down":
                return _check_down(store, migrations, arguments.area)
            return _check(store, migrations)
        if arguments.command == "status":
            return _status(store, migrations)
        if arguments.command == "up":
            return _up(store, migrations, modes["dry-run"])
        return _down(store, migrations, arguments.area, modes["dry-run"])


def _modes(arguments: argparse.Namespace) -> dict[str, bool]:
    config = {} if arguments.config is None else load_switches(arguments.config, MODES)
    modes = {
        mode: bool(vars(arguments)[mode] or config.get(mode, False)) for mode in MODES
    }
    if all(modes.values()):
        raise MigrationError(messages.ERR_BOTH_MODES)
    return modes


def _check(store: Store, migrations: list[Migration]) -> int:
    count = len(pending(store, migrations))
    print(
        messages.PENDING_COUNT.format(count=count)
        if count
        else messages.NOTHING_PENDING
    )
    return 1 if count else 0


def _check_down(store: Store, migrations: list[Migration], area: str) -> int:
    migration = newest(store, migrations, area)
    if migration is None:
        print(messages.NOTHING_TO_REVERT.format(area=area))
        return 0
    print(messages.CAN_REVERT.format(area=area, label=migration.label))
    return 1


def _status(store: Store, migrations: list[Migration]) -> int:
    waiting = pending(store, migrations)
    for migration in migrations:
        text = (
            messages.STATUS_PENDING if migration in waiting else messages.STATUS_APPLIED
        )
        print(text.format(label=migration.label))
    return 0


def _up(store: Store, migrations: list[Migration], dry_run: bool) -> int:
    def say(migration: Migration) -> None:
        template = messages.WOULD_APPLY if dry_run else messages.APPLIED
        print(template.format(label=migration.label), flush=True)

    if dry_run:
        done = pending(store, migrations)
        for migration in done:
            say(migration)
    else:
        done = up(store, migrations, say)
    if not done:
        print(messages.NOTHING_PENDING)
    return 0


def _down(store: Store, migrations: list[Migration], area: str, dry_run: bool) -> int:
    find = newest if dry_run else down
    migration = find(store, migrations, area)
    if migration is None:
        print(messages.NOTHING_TO_REVERT.format(area=area))
        return 0
    template = messages.WOULD_REVERT if dry_run else messages.REVERTED
    print(template.format(label=migration.label))
    return 0

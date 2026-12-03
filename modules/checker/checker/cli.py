"""The `checker` command line (PRD OPS-05; checker design §6.2).

Options common to every command: --dry-run, --check and --config (decision 0020: the command line
wins over the config file). No command is built yet, so every run that is not a dry run exits
with 2: an unbuilt check must never look like a passed one. Nothing is read except the --config
file, and nothing is written, so there is nothing to undo.
"""

import argparse
import datetime
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from . import messages
from .commands import COMMANDS, GROUP_HELP, Command
from .config import ConfigValue, load_config
from .errors import UsageError

EXIT_OK = 0
EXIT_ERROR = 2
MODES = ("dry-run", "check")
DATE_FORM = re.compile(r"\d{4}-\d{2}-\d{2}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="checker", description=messages.PROGRAM_HELP, allow_abbrev=False
    )
    top = parser.add_subparsers(required=True)
    groups: dict[str, "argparse._SubParsersAction[argparse.ArgumentParser]"] = {}
    for command in COMMANDS:
        parent = top
        if len(command.words) == 2:
            group = command.words[0]
            if group not in groups:
                holder = top.add_parser(
                    group, help=GROUP_HELP[group], allow_abbrev=False
                )
                groups[group] = holder.add_subparsers(required=True)
            parent = groups[group]
        _add_command(parent, command)
    return parser


def _add_command(
    parent: "argparse._SubParsersAction[argparse.ArgumentParser]", command: Command
) -> None:
    parser = parent.add_parser(
        command.words[-1],
        help=command.help,
        description=command.help,
        allow_abbrev=False,
    )
    parser.set_defaults(command=command)
    for option in command.options:
        if option.positional:
            # Optional here because the --config file may supply it; checked after merging.
            parser.add_argument(option.name, nargs="?", help=option.help)
        else:
            parser.add_argument(f"--{option.name}", dest=option.name, help=option.help)
    parser.add_argument(
        "--dry-run", dest="dry-run", action="store_true", help=messages.HELP_DRY_RUN
    )
    parser.add_argument(
        "--check", dest="check", action="store_true", help=messages.HELP_CHECK
    )
    parser.add_argument("--config", type=Path, help=messages.HELP_CONFIG)


def settings_for(arguments: argparse.Namespace) -> dict[str, ConfigValue]:
    """Merge the command line over the --config file and check the result."""
    command: Command = arguments.command
    allowed: dict[str, type] = {option.name: str for option in command.options}
    allowed.update({mode: bool for mode in MODES})
    settings: dict[str, ConfigValue] = {}
    if arguments.config is not None:
        settings = load_config(arguments.config, allowed)
    given = vars(arguments)
    for name, kind in allowed.items():
        value = given[name]
        # A flag can only switch an option on, so an absent flag keeps the config value.
        if value is True or (kind is str and value is not None):
            settings[name] = value
    for option in command.options:
        if option.required and not settings.get(option.name):
            raise UsageError(messages.ERR_MISSING.format(name=option.name))
    if settings.get("dry-run") and settings.get("check"):
        raise UsageError(messages.ERR_BOTH_MODES)
    if "as-of" in settings:
        _require_date(str(settings["as-of"]))
    return settings


def _require_date(text: str) -> None:
    # fromisoformat alone would also accept 20261203.
    if DATE_FORM.fullmatch(text):
        try:
            datetime.date.fromisoformat(text)
            return
        except ValueError:
            pass
    raise UsageError(messages.ERR_AS_OF)


def plan_for(command: Command, settings: dict[str, ConfigValue]) -> str:
    """One sentence saying what the command would do with these settings."""
    values = {
        option.name.replace("-", "_"): settings.get(
            option.name, messages.VALUE_NOT_GIVEN
        )
        for option in command.options
    }
    if "as-of" not in settings:
        values["as_of"] = messages.VALUE_TODAY
    template = command.plan
    if "undo" in settings:
        template = messages.PLAN_INTEGRATION_UNDO
    return template.format(**values)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    command: Command = arguments.command
    try:
        settings = settings_for(arguments)
    except UsageError as error:
        print(messages.ERROR.format(message=error), file=sys.stderr)
        return EXIT_ERROR
    if settings.get("dry-run"):
        plan = plan_for(command, settings)
        print(messages.DRY_RUN.format(plan=plan, requirement=command.requirement))
        return EXIT_OK
    text = messages.NOT_BUILT.format(
        command=command.name, requirement=command.requirement
    )
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return EXIT_ERROR

"""The `checker` command line (PRD OPS-05; checker design §6.2).

Options common to every command: --dry-run, --check and --config (decision 0020: the command line
wins over the config file). A command that is not built yet exits with 2 on every run that is
not a dry run: an unbuilt check must never look like a passed one.
"""

import argparse
import datetime
import io
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from . import integration, messages, roles
from .commands import COMMANDS, GROUP_HELP, Command
from .config import ConfigValue, load_config
from .errors import UsageError

EXIT_OK = 0
EXIT_ERROR = 2
MODES = ("dry-run", "check")
DATE_FORM = re.compile(r"\d{4}-\d{2}-\d{2}")
OPTION_NAME = re.compile(r"--[a-z][a-z-]*(=|$)")


def _run_check(settings: Mapping[str, ConfigValue]) -> int:
    # Imported here: it needs libs/ on the import path, which the other commands do not.
    from .check import run_check

    return run_check(settings)


def _run_diff(settings: Mapping[str, ConfigValue]) -> int:
    # Imported here so that the other commands need nothing from libs/.
    from .compare_report import run_diff

    return run_diff(
        str(settings["model-a"]), str(settings["model-b"]), bool(settings.get("json"))
    )


# The commands that are built; the others still answer "not built" with exit 2.
HANDLERS: dict[str, Callable[[Mapping[str, ConfigValue]], int]] = {
    "check": _run_check,
    "roles": roles.run_command,
    "runs delete": roles.delete_command,
    "integration": integration.run_command,
    "diff": _run_diff,
}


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
        elif option.flag:
            parser.add_argument(
                f"--{option.name}",
                dest=option.name,
                action="store_true",
                help=option.help,
            )
        else:
            parser.add_argument(f"--{option.name}", dest=option.name, help=option.help)
    for flag in command.flags:
        parser.add_argument(
            f"--{flag.name}", dest=flag.name, action="store_true", help=flag.help
        )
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
    allowed: dict[str, type] = {
        option.name: bool if option.flag else str for option in command.options
    }
    allowed.update({mode: bool for mode in MODES})
    allowed.update({flag.name: bool for flag in command.flags})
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
        # An empty date is left to the date check, which says what form to use.
        if settings.get(option.name) == "" and option.name != "as-of":
            raise UsageError(messages.ERR_EMPTY.format(name=option.name))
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
    if command.words == ("roles",) and "course" not in settings:
        values["course"] = messages.ROLES_COURSE_FROM_FILE
    template = command.plan
    if "undo" in settings:
        template = messages.PLAN_INTEGRATION_UNDO
    return template.format(**values)


def main(argv: Sequence[str] | None = None) -> int:
    _tolerate_any_text()
    parser = build_parser()
    arguments, unknown = parser.parse_known_args(argv)
    if unknown:
        _refuse(parser, unknown)
    try:
        return _run(arguments)
    except UsageError as error:
        text = str(error)
    except Exception as error:
        # Exit 1 means "problems found" (design §6.2), so a crash must never produce it. Only the
        # class name is shown: an error's text can quote a file.
        text = messages.ERR_UNEXPECTED.format(kind=type(error).__name__)
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return EXIT_ERROR


def _refuse(parser: argparse.ArgumentParser, unknown: list[str]) -> None:
    """argparse would print unknown arguments whole. A value can be a secret, so only the names of
    unknown `--options` are repeated."""
    names = [text.split("=", 1)[0] for text in unknown if OPTION_NAME.match(text)]
    parser.error(
        messages.ERR_UNKNOWN_ARGUMENTS.format(
            count=len(unknown), names=", ".join(names) or messages.VALUE_NOT_GIVEN
        )
    )


def _tolerate_any_text() -> None:
    """A path the console's encoding cannot show is escaped instead of crashing the command."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")


def _run(arguments: argparse.Namespace) -> int:
    command: Command = arguments.command
    settings = settings_for(arguments)
    handler = HANDLERS.get(command.name)
    if settings.get("dry-run"):
        plan = plan_for(command, settings)
        template = messages.DRY_RUN if handler is None else messages.DRY_RUN_BUILT
        print(template.format(plan=plan, requirement=command.requirement))
        return EXIT_OK
    if handler is not None:
        return handler(settings)
    text = messages.NOT_BUILT.format(
        command=command.name, requirement=command.requirement
    )
    print(messages.ERROR.format(message=text), file=sys.stderr)
    return EXIT_ERROR

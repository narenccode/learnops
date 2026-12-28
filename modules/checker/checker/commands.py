"""The commands of checker design §6.2 and the options of each.

This table drives both the argument parser and the keys a --config file may use, so the two
cannot drift apart. A later pull request that builds a command adds its handler here.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from . import messages


@dataclass(frozen=True)
class Option:
    name: str  # also the --config key (decision 0020)
    help: str
    positional: bool = False
    required: bool = False
    flag: bool = False  # on or off, no value


@dataclass(frozen=True)
class Command:
    words: tuple[str, ...]
    help: str
    requirement: str
    plan: str
    options: tuple[Option, ...] = ()
    flags: tuple[Option, ...] = ()  # on or off, also --config keys

    @property
    def name(self) -> str:
        return " ".join(self.words)


COMMANDS: tuple[Command, ...] = (
    Command(
        words=("check",),
        help=messages.HELP_CHECK_COMMAND,
        requirement="FR-C-03, FR-C-04",
        plan=messages.PLAN_CHECK,
        options=(
            Option("input", messages.HELP_INPUT, positional=True, required=True),
            Option("reference-model", messages.HELP_REFERENCE_MODEL),
            Option("target-points", messages.HELP_TARGET_POINTS),
            Option("as-of", messages.HELP_AS_OF),
            Option("json", messages.HELP_JSON, flag=True),
        ),
    ),
    Command(
        words=("diff",),
        help=messages.HELP_DIFF_COMMAND,
        requirement="FR-C-05",
        plan=messages.PLAN_DIFF,
        options=(
            Option("model-a", messages.HELP_MODEL_A, positional=True, required=True),
            Option("model-b", messages.HELP_MODEL_B, positional=True, required=True),
        ),
        flags=(Option("json", messages.HELP_JSON),),
    ),
    Command(
        words=("roles",),
        help=messages.HELP_ROLES_COMMAND,
        requirement="FR-C-06, FR-C-07",
        plan=messages.PLAN_ROLES,
        options=(
            Option("expectations", messages.HELP_EXPECTATIONS, required=True),
            Option("course", messages.HELP_COURSE),
        ),
    ),
    Command(
        words=("integration",),
        help=messages.HELP_INTEGRATION_COMMAND,
        requirement="FR-C-08",
        plan=messages.PLAN_INTEGRATION,
        options=(
            Option("backup", messages.HELP_BACKUP),
            Option("build-id", messages.HELP_BUILD_ID),
            Option("expectations", messages.HELP_EXPECTATIONS),
            Option("undo", messages.HELP_UNDO),
        ),
    ),
    Command(
        words=("runs", "delete"),
        help=messages.HELP_RUNS_DELETE_COMMAND,
        requirement="FR-C-04, FR-C-06",
        plan=messages.PLAN_RUNS_DELETE,
        options=(
            Option("run-id", messages.HELP_RUN_ID, positional=True, required=True),
        ),
    ),
)

GROUP_HELP: Mapping[str, str] = {"runs": messages.HELP_RUNS_COMMAND}

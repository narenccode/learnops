"""The `--config <file>` of the Studio commands (PRD OPS-05, decision 0020).

YAML; the keys are the command's option names. No secrets: the database address stays in the environment.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import yaml

from . import messages

_MAX_BYTES = 64 * 1024  # a handful of options; anything larger is the wrong file


class BadConfig(Exception):
    """The file cannot be used. The message says what to write instead."""


def load_options(path: Path, allowed: Mapping[str, type]) -> dict[str, object]:
    """The options the file sets. `allowed` maps each option name to `bool` or `str`."""
    keys = ", ".join(allowed)
    try:
        with path.open("rb") as handle:
            data = handle.read(_MAX_BYTES + 1)
        if len(data) > _MAX_BYTES:
            raise ValueError("too long")
        loaded = yaml.safe_load(data.decode("utf-8"))
    except (OSError, ValueError, yaml.YAMLError, RecursionError):
        raise BadConfig(
            messages.CLI_CONFIG_UNREADABLE.format(path=path, keys=keys)
        ) from None
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise BadConfig(messages.CLI_CONFIG_UNREADABLE.format(path=path, keys=keys))
    for key, value in loaded.items():
        if key not in allowed:
            raise BadConfig(
                messages.CLI_CONFIG_UNKNOWN.format(path=path, key=key, keys=keys)
            )
        if not isinstance(value, allowed[key]):
            wanted = "true or false" if allowed[key] is bool else "text in quotes"
            raise BadConfig(
                messages.CLI_CONFIG_TYPE.format(
                    path=path, key=key, wanted=wanted, keys=keys
                )
            )
    return loaded

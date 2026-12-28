"""The --config file (decision 0020): YAML, keys are option names, unknown keys refused.

A config file never holds a secret (PRD C-06). Error texts therefore name keys and line numbers
only, never the file's content.
"""

import datetime
from collections.abc import Mapping
from pathlib import Path

from . import messages
from .errors import UsageError
from .yaml_safe import YamlProblem, read_yaml

ConfigValue = str | bool


def load_config(path: Path, allowed: Mapping[str, type]) -> dict[str, ConfigValue]:
    """Read `path` and return its settings. `allowed` maps each key to `str` or `bool`."""
    keys = ", ".join(allowed)
    loaded = _read_yaml(path, keys)
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise UsageError(messages.ERR_CONFIG_SHAPE.format(path=path, keys=keys))
    config: dict[str, ConfigValue] = {}
    for key, value in loaded.items():
        if key not in allowed:
            raise UsageError(
                messages.ERR_CONFIG_UNKNOWN.format(path=path, key=key, keys=keys)
            )
        config[key] = _typed(path, key, value, allowed[key])
    return config


def _read_yaml(path: Path, keys: str) -> object:
    try:
        return read_yaml(path)
    except YamlProblem as problem:
        raise UsageError(
            messages.ERR_CONFIG_READ.format(path=path, reason=problem, keys=keys)
        ) from None


def _typed(path: Path, key: str, value: object, expected: type) -> ConfigValue:
    if expected is bool and isinstance(value, bool):
        return value
    if expected is str:
        if isinstance(value, str):
            return value
        # YAML reads an unquoted 2026-12-03 as a date. A date with a time is passed on as text,
        # so the option's own check refuses it.
        if isinstance(value, datetime.date):
            return value.isoformat()
    wanted = messages.EXPECTED_BOOL if expected is bool else messages.EXPECTED_TEXT
    raise UsageError(
        messages.ERR_CONFIG_TYPE.format(path=path, key=key, expected=wanted)
    )


def repository_root(file: str) -> Path:
    """The checkout that holds `file` (modules/checker/checker/...). The container image has no
    modules/ folders, so there the answer is the folder that holds the package."""
    parents = Path(file).resolve().parents
    return parents[3] if len(parents) > 3 else parents[1]

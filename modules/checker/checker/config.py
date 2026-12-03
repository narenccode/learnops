"""The --config file (decision 0020): YAML, keys are option names, unknown keys refused.

A config file never holds a secret (PRD C-06). Error texts therefore name keys and line numbers
only, never the file's content.
"""

import datetime
from collections.abc import Mapping
from pathlib import Path

import yaml

from . import messages
from .errors import UsageError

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
        loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
        return loaded
    except OSError as error:
        reason = error.strerror or type(error).__name__
    except UnicodeDecodeError:
        reason = messages.REASON_NOT_UTF8
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        place = "" if mark is None else messages.REASON_PLACE.format(line=mark.line + 1)
        reason = messages.REASON_BAD_YAML.format(place=place)
    except ValueError:
        # PyYAML raises this, not a YAMLError, for an unquoted date such as 2026-02-30.
        reason = messages.REASON_BAD_YAML.format(place="")
    raise UsageError(
        messages.ERR_CONFIG_READ.format(path=path, reason=reason, keys=keys)
    )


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

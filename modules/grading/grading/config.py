"""The --config file (decision 0020): YAML, keys are option names, unknown keys refused.

A config file never holds a secret (PRD C-06), so an error names a key or a line, never a value.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from pathlib import Path
from typing import Any

import yaml

from . import messages
from .errors import UsageError

ConfigValue = str | bool


class _NoRepeatsLoader(yaml.SafeLoader):
    """A repeated key is refused instead of silently keeping the last value."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        keys = [k.value for k, _ in node.value if isinstance(k, yaml.ScalarNode)]
        if len(keys) != len(set(keys)):
            raise UsageError(messages.CONFIG_REPEATED_KEY)
        return super().construct_mapping(node, deep=deep)


def load_config(path: Path, allowed: Mapping[str, type]) -> dict[str, ConfigValue]:
    """The settings in `path`. `allowed` maps each key to `str` or `bool`."""
    names = ", ".join(allowed)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise UsageError(messages.CONFIG_UNREADABLE.format(keys=names)) from None
    try:
        loaded = yaml.load(text, Loader=_NoRepeatsLoader)  # noqa: S506  # a SafeLoader subclass
    except yaml.YAMLError:
        raise UsageError(messages.CONFIG_NOT_YAML.format(keys=names)) from None
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise UsageError(messages.CONFIG_NOT_MAPPING.format(keys=names))
    settings: dict[str, ConfigValue] = {}
    for key, value in loaded.items():
        if not isinstance(key, str) or key not in allowed:
            raise UsageError(messages.CONFIG_UNKNOWN_KEY.format(keys=names))
        if type(value) is not allowed[key]:
            raise UsageError(messages.CONFIG_WRONG_TYPE.format(key=key))
        settings[key] = str(value) if allowed[key] is str else bool(value)
    return settings

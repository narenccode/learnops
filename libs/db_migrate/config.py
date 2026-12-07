"""The --config file (decision 0020). It never holds the database address, which is a secret."""

from collections.abc import Hashable, Sequence
from pathlib import Path
from typing import Any

import yaml

from . import messages
from .runner import MigrationError


class _Loader(yaml.SafeLoader):
    """SafeLoader that refuses a repeated key: keeping the last value could switch a dry run off."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        seen: set[str] = set()
        for key_node, _ in node.value:
            if isinstance(key_node, yaml.ScalarNode):
                if key_node.value in seen:
                    raise _RepeatedKey(key_node.value)
                seen.add(key_node.value)
        return super().construct_mapping(node, deep=deep)


class _RepeatedKey(Exception):
    pass


def load_switches(path: Path, allowed: Sequence[str]) -> dict[str, bool]:
    """Every option the file may set is a switch, so every value is true or false."""
    unreadable = MigrationError(messages.ERR_CONFIG_READ.format(path=path))
    try:
        # _Loader is a SafeLoader, so no object can be constructed from the file.
        loaded: object = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
    except _RepeatedKey as repeated:
        raise MigrationError(
            messages.ERR_CONFIG_REPEATED.format(path=path, key=repeated)
        ) from None
    except Exception:
        # PyYAML also raises plain errors, and their text can quote the file.
        raise unreadable from None
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise unreadable
    switches: dict[str, bool] = {}
    for key, value in loaded.items():
        if key not in allowed:
            keys = ", ".join(allowed)
            raise MigrationError(
                messages.ERR_CONFIG_UNKNOWN.format(path=path, key=key, keys=keys)
            )
        if not isinstance(value, bool):
            raise MigrationError(messages.ERR_CONFIG_TYPE.format(path=path, key=key))
        switches[key] = value
    return switches

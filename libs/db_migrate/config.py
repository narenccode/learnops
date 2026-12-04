"""The --config file (decision 0020). It never holds the database address, which is a secret."""

from collections.abc import Sequence
from pathlib import Path

import yaml

from . import messages
from .runner import MigrationError


def load_switches(path: Path, allowed: Sequence[str]) -> dict[str, bool]:
    """Every option the file may set is a switch, so every value is true or false."""
    unreadable = MigrationError(messages.ERR_CONFIG_READ.format(path=path))
    try:
        loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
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

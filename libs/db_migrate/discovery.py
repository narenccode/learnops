"""Finds the migration files: `libs/db_migrate/migrations/shared/` first, then every
`modules/<name>/migrations/`. A migration touches only the schema of its own area."""

import re
from pathlib import Path

from . import messages
from .runner import SHARED, Migration, MigrationError

SHARED_FOLDER = Path("libs") / "db_migrate" / "migrations" / SHARED
FILE_NAME = re.compile(
    r"(?P<stem>(?P<version>\d{4})_[a-z0-9_]+)\.(?P<direction>up|down)\.sql"
)


def discover(root: Path) -> list[Migration]:
    """Every migration under `root`, in the order `up` applies them."""
    found = _area(root / SHARED_FOLDER, SHARED)
    for folder in sorted(root.glob("modules/*/migrations")):
        found += _area(folder, folder.parent.name)
    return found


def _area(folder: Path, area: str) -> list[Migration]:
    files: dict[str, dict[str, Path]] = {}
    for path in sorted(folder.glob("*.sql")):
        match = FILE_NAME.fullmatch(path.name)
        if match is None:
            raise MigrationError(messages.ERR_BAD_NAME.format(path=path))
        files.setdefault(match["stem"], {})[match["direction"]] = path
    migrations: list[Migration] = []
    for stem in sorted(files):
        label = f"{area}/{stem}"
        if "up" not in files[stem]:
            raise MigrationError(messages.ERR_NO_UP.format(label=label))
        if "down" not in files[stem]:
            raise MigrationError(messages.ERR_NO_DOWN.format(label=label))
        version = int(stem[:4])
        if migrations and version == migrations[-1].version:
            raise MigrationError(messages.ERR_TWICE.format(version=version, area=area))
        expected = len(migrations) + 1
        if version != expected:
            raise MigrationError(
                messages.ERR_GAP.format(label=label, expected=expected, area=area)
            )
        up_sql = files[stem]["up"].read_text(encoding="utf-8")
        down_sql = files[stem]["down"].read_text(encoding="utf-8")
        migrations.append(Migration(area, version, stem, up_sql, down_sql))
    return migrations

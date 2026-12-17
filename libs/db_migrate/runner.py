"""What to apply or revert. The database is behind `Store`, so this logic needs no server."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from . import messages

SHARED = "shared"


class MigrationError(Exception):
    """The migrations or the database are not in a state the runner may change."""


@dataclass(frozen=True)
class Migration:
    area: str
    version: int
    name: str  # NNNN_words
    up_sql: str
    down_sql: str

    @property
    def label(self) -> str:
        return f"{self.area}/{self.name}"

    @property
    def checksum(self) -> str:
        # Line endings differ between checkouts; the SQL does not.
        text = self.up_sql.replace("\r\n", "\n")
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Applied:
    area: str
    version: int
    checksum: str


class Store(Protocol):
    def applied(self) -> list[Applied]: ...

    def apply(self, migration: Migration) -> None:
        """Run the up script and record it, in one transaction."""

    def revert(self, migration: Migration) -> None:
        """Run the down script and remove the record, in one transaction."""


def pending(store: Store, migrations: list[Migration]) -> list[Migration]:
    """The migrations not yet applied, after checking that the applied ones still match."""
    done = _checked(store, migrations)
    return [m for m in migrations if (m.area, m.version) not in done]


def up(
    store: Store,
    migrations: list[Migration],
    applied: Callable[[Migration], None] = lambda _: None,
) -> list[Migration]:
    """`applied` is called after each migration commits, so a later failure hides none of them."""
    todo = pending(store, migrations)
    for migration in todo:
        _run_one(store.apply, migration)
        applied(migration)
    return todo


def newest(store: Store, migrations: list[Migration], area: str) -> Migration | None:
    """The migration `down <area>` would revert."""
    done = _checked(store, migrations)
    if area == SHARED:
        others = sorted({name for name, _ in done if name != SHARED})
        if others:
            raise MigrationError(
                messages.ERR_SHARED_IN_USE.format(areas=", ".join(others))
            )
    applied = [m for m in migrations if m.area == area and (m.area, m.version) in done]
    return applied[-1] if applied else None


def down(store: Store, migrations: list[Migration], area: str) -> Migration | None:
    migration = newest(store, migrations, area)
    if migration is not None:
        _run_one(store.revert, migration)
    return migration


def _run_one(step: Callable[[Migration], None], migration: Migration) -> None:
    try:
        step(migration)
    except Exception as error:
        # Only the class name: a driver's error text can hold the database address.
        text = messages.ERR_FAILED.format(
            label=migration.label, kind=type(error).__name__
        )
        raise MigrationError(text) from error


def _checked(store: Store, migrations: list[Migration]) -> set[tuple[str, int]]:
    known = {(m.area, m.version): m for m in migrations}
    done: set[tuple[str, int]] = set()
    for row in store.applied():
        migration = known.get((row.area, row.version))
        if migration is None:
            raise MigrationError(
                messages.ERR_UNKNOWN_APPLIED.format(area=row.area, version=row.version)
            )
        if migration.checksum != row.checksum:
            raise MigrationError(messages.ERR_CHANGED.format(label=migration.label))
        done.add((row.area, row.version))
    return done

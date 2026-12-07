"""The `Store` on PostgreSQL 16, with the record of applied migrations in
`shared.schema_migration`."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg

from .runner import Applied, Migration

# One runner at a time. The number is arbitrary and only has to stay the same.
LOCK_KEY = 4_716_001
EXISTS = "SELECT to_regclass('shared.schema_migration') IS NOT NULL"
CREATE = """
CREATE SCHEMA IF NOT EXISTS shared;
CREATE TABLE IF NOT EXISTS shared.schema_migration (
    area       text        NOT NULL,
    version    integer     NOT NULL,
    name       text        NOT NULL,
    checksum   text        NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (area, version)
);
"""


class PostgresStore:
    def __init__(self, connection: "psycopg.Connection[Any]") -> None:
        self._connection = connection

    def applied(self) -> list[Applied]:
        exists = self._connection.execute(EXISTS).fetchone()
        if exists is None or not exists[0]:
            return []
        rows = self._connection.execute(
            "SELECT area, version, checksum FROM shared.schema_migration ORDER BY area, version"
        ).fetchall()
        return [Applied(area, version, checksum) for area, version, checksum in rows]

    def apply(self, migration: Migration) -> None:
        with self._connection.transaction():
            # As bytes: the script is a file of this repository, never input.
            self._connection.execute(migration.up_sql.encode("utf-8"))
            self._connection.execute(
                "INSERT INTO shared.schema_migration (area, version, name, checksum) "
                "VALUES (%s, %s, %s, %s)",
                (migration.area, migration.version, migration.name, migration.checksum),
            )

    def revert(self, migration: Migration) -> None:
        with self._connection.transaction():
            self._connection.execute(migration.down_sql.encode("utf-8"))
            self._connection.execute(
                "DELETE FROM shared.schema_migration WHERE area = %s AND version = %s",
                (migration.area, migration.version),
            )


@contextmanager
def open_store(url: str, *, write: bool) -> Iterator[PostgresStore]:
    """`write=False` opens a read-only session and creates nothing (--dry-run, --check, status)."""
    with psycopg.connect(url, autocommit=True) as connection:
        if write:
            connection.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
            connection.execute(CREATE)
        else:
            connection.execute("SET default_transaction_read_only = on")
        yield PostgresStore(connection)

"""The guard of test_postgres.py, without a server: a database that is not empty is refused."""

from __future__ import annotations

from typing import Any

import pytest

from db_migrate.tests.test_postgres import require_empty


class Found:
    def __init__(self, rows: list[tuple[str]]) -> None:
        self.rows = rows
        self.statements = 0

    def execute(self, statement: Any) -> Found:
        self.statements += 1
        return self

    def fetchall(self) -> list[tuple[str]]:
        return self.rows


def test_a_database_with_anything_in_it_is_refused_after_one_read() -> None:
    connection = Found([("shared",)])
    with pytest.raises(pytest.fail.Exception, match="not an empty database"):
        require_empty(connection)
    assert connection.statements == 1


def test_an_empty_database_is_accepted() -> None:
    require_empty(Found([]))

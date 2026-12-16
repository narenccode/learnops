"""Put the module and libs/ on the path, and stand in for PostgreSQL's audit table. No `__init__.py` here."""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parents[1], HERE.parents[3] / "libs"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


class AuditDatabase:
    def __init__(self) -> None:
        self.entries: list[Any] = []

    def execute(self, query: str, params: Any = None) -> "AuditDatabase":
        self.entries.append(params)
        return self

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def audit(monkeypatch: pytest.MonkeyPatch) -> AuditDatabase:
    from video import step_audit

    database = AuditDatabase()
    monkeypatch.setattr(step_audit, "_connect", lambda url: database)
    return database

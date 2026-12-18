"""Make the `video` package and the fake runner importable when pytest runs from the repository root.

No `__init__.py` here: a package named `tests` would clash with other modules' test folders.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parents[1]
for folder in (MODULE_ROOT, HERE, MODULE_ROOT.parents[1] / "libs"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


class AuditDatabase:
    """Stands in for PostgreSQL: keeps the audit entries a command records."""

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

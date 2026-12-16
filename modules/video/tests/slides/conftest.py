"""Put the module, libs/ and the shared fake runner on the path. No `__init__.py` here."""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parents[1], HERE.parents[3] / "libs", HERE.parent / "transcode"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from media_storage.local import LocalStore  # noqa: E402


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    media = LocalStore(tmp_path / "media")
    media.put_bytes("courses/intro/01-basics/01-welcome/720p.mp4", b"fake-video")
    return media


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

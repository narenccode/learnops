"""FR-S-12 (slice 3b, PRD OPS-10): the worker polls the practice queue next to the other queues.

The queues are stand-ins, so no database is needed; what the practice step does is tested in
test_practice_queue_sql.py.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from studio import builds, import_queue, validations, worker
from studio.config import Settings
from studio.practice import queue


def settings(tmp_path: Path) -> Settings:
    return Settings.from_env(
        {
            "STUDIO_DATABASE_URL": "postgresql://studio@127.0.0.1:1/studio",
            "STUDIO_STORAGE_ROOT": str(tmp_path / "store"),
            "STUDIO_PRACTICE_ENABLED": "true",
        }
    )


@pytest.fixture
def polled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    @contextmanager
    def connection(*_: Any, **__: Any) -> Iterator[object]:
        yield object()

    def stand_in(name: str, result: bool) -> Any:
        def process_one(*_: Any, **__: Any) -> bool:
            calls.append(name)
            return result

        return process_one

    monkeypatch.setattr(worker, "writable_connection", connection)
    monkeypatch.setattr(validations, "process_one", stand_in("validations", False))
    monkeypatch.setattr(builds, "process_one", stand_in("builds", False))
    monkeypatch.setattr(import_queue, "process_one", stand_in("imports", False))
    monkeypatch.setattr(queue, "process_one", stand_in("practice", True))
    return calls


def test_a_poll_looks_at_the_practice_queue_last_and_reports_its_work(
    tmp_path: Path, polled: list[str]
) -> None:
    work = worker.make_work(settings(tmp_path))
    assert work is not None
    assert work() is True  # only the practice step had a job
    assert polled == ["validations", "builds", "imports", "practice"]


def test_the_practice_step_is_given_the_workers_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, polled: list[str]
) -> None:
    seen: dict[str, Any] = {}

    def process_one(*args: Any, **kwargs: Any) -> bool:
        seen.update(kwargs)
        return False

    monkeypatch.setattr(queue, "process_one", process_one)
    work = worker.make_work(settings(tmp_path))
    assert work is not None
    assert work() is False
    assert seen["worker_id"].endswith(f"-{__import__('os').getpid()}")

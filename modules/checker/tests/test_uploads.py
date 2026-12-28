"""Upload intake (FR-C-09, SEC-05). The database step is faked: its SQL is tested in test_runs."""

from __future__ import annotations

import datetime
import os
import gzip
import io
import stat
import uuid
from pathlib import Path
from typing import Any

import pytest

from checker import runs, uploads

OWNER = runs.Owner("https://moodle.invalid", "7", "42")
DAY = datetime.date(2026, 12, 12)
BACKUP = gzip.compress(b"anything")


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[runs.Source, runs.Owner]]:
    seen: list[tuple[runs.Source, runs.Owner]] = []

    def create(
        connection: object, source: runs.Source, run_date: object, owner: Any
    ) -> uuid.UUID:
        seen.append((source, owner))
        return uuid.uuid4()

    monkeypatch.setattr(runs, "create", create)
    return seen


def queue(
    tmp_path: Path, data: bytes = BACKUP, name: str = "course.mbz", limit: int = 1000
) -> Any:
    return uploads.queue_backup(
        object(),  # type: ignore[arg-type]
        io.BytesIO(data),
        name,
        owner=OWNER,
        run_date=DAY,
        upload_dir=tmp_path,
        max_bytes=limit,
    )


def test_the_file_is_stored_under_a_random_name_and_queued_for_the_course(
    tmp_path: Path, queued: list[Any]
) -> None:
    queue(tmp_path, name="My course.MBZ")
    [(source, owner)] = queued
    assert owner == OWNER and source.name == "My course.MBZ" and source.kind == "mbz"
    [stored] = list(tmp_path.iterdir())
    assert stored.name == source.upload and "course" not in stored.name
    assert stored.read_bytes() == BACKUP
    if os.name != "nt":  # Windows has no such file mode
        assert stat.S_IMODE(stored.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    "data, name, code",
    [
        (BACKUP, "course.zip", "upload_not_mbz"),
        (BACKUP, "../course.mbz", "upload_bad_name"),
        (BACKUP, "a\x00.mbz", "upload_bad_name"),
        (BACKUP, "x" * 300 + ".mbz", "upload_bad_name"),
        (b"", "course.mbz", "upload_empty"),
        (b"PK\x03\x04 a zip", "course.mbz", "upload_not_mbz"),
        (b"\x1f", "course.mbz", "upload_not_mbz"),
        (BACKUP + b"0" * 2000, "course.mbz", "upload_too_large"),
    ],
)
def test_a_refused_upload_queues_nothing_and_leaves_no_file(
    tmp_path: Path, queued: list[Any], data: bytes, name: str, code: str
) -> None:
    with pytest.raises(uploads.UploadRefused) as refused:
        queue(tmp_path, data, name)
    assert refused.value.code == code and refused.value.message
    assert queued == [] and list(tmp_path.iterdir()) == []


def test_an_upload_exactly_at_the_limit_is_accepted(
    tmp_path: Path, queued: list[Any]
) -> None:
    queue(tmp_path, limit=len(BACKUP))
    assert len(queued) == 1


def test_a_database_failure_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("database down")

    monkeypatch.setattr(runs, "create", fail)
    with pytest.raises(RuntimeError):
        queue(tmp_path)
    assert list(tmp_path.iterdir()) == []

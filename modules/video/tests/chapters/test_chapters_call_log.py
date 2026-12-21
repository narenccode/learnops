"""FR-V-05 (part), PRD B5.3: a real chapters run logs its model call to shared.model_calls."""

from typing import Any
from uuid import uuid4

import pytest
from model_interface import PostgresCallLogger
from model_interface.call_log import get_call_logger

from media_storage.local import LocalStore
from video.chapters import cli
from test_chapters_step import (
    GOOD,
    LESSON,
    SECRET_WORDS,
    SEGMENTS,
    answer,
    put_transcript,
)

URL = "postgresql://u:hunter2@db.example.invalid/x"


class Rows:
    """A stand-in for the autocommit connection the call logger writes to."""

    def __init__(self, fail: bool = False) -> None:
        self.rows: list[Any] = []
        self.fail = fail
        self.closed = False

    def execute(self, query: str, params: Any = None) -> "Rows":
        if self.fail:
            raise RuntimeError("s3cretvalue")
        self.rows.append(params)
        return self

    def fetchone(self) -> tuple[Any, ...]:
        return (uuid4(),)

    def close(self) -> None:
        self.closed = True


def real_run(store: LocalStore, connect: Any, *args: str) -> int:
    return cli.main(
        [LESSON, *args], store=store, now=lambda: "20261207T100000Z",
        connect=connect, log_calls=True,
    )  # fmt: skip


def test_a_real_run_writes_one_row_for_its_call_and_no_text(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIDEO_DATABASE_URL", URL)
    put_transcript(store, SEGMENTS)
    answer(GOOD)
    database = Rows()
    assert real_run(store, lambda url: database) == 0
    assert len(database.rows) == 1
    assert "video_chapters" in database.rows[0] and "ok" in database.rows[0]
    assert SECRET_WORDS not in repr(database.rows)
    assert database.closed
    assert not isinstance(get_call_logger(), PostgresCallLogger)


def test_without_a_database_address_no_model_is_called_and_nothing_is_written(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("VIDEO_DATABASE_URL", raising=False)
    put_transcript(store, SEGMENTS)
    fake = answer(GOOD)

    def never(url: str) -> Any:
        pytest.fail("connected without an address")

    assert real_run(store, never) == 2
    assert "VIDEO_DATABASE_URL" in capsys.readouterr().err
    assert fake.requests == [] and not store.exists(f"{LESSON}/chapters.json")


def test_a_call_that_cannot_be_logged_writes_no_chapters_and_shows_no_text(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("VIDEO_DATABASE_URL", URL)
    put_transcript(store, SEGMENTS)
    answer(GOOD)
    assert real_run(store, lambda url: Rows(fail=True)) == 2
    shown = capsys.readouterr().err
    assert "s3cretvalue" not in shown and "hunter2" not in shown
    assert not store.exists(f"{LESSON}/chapters.json")


@pytest.mark.parametrize("flag", ["--dry-run", "--check"])
def test_dry_run_and_check_connect_to_nothing(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv("VIDEO_DATABASE_URL", URL)
    put_transcript(store, SEGMENTS)

    def never(url: str) -> Any:
        pytest.fail("connected for a read-only run")

    assert real_run(store, never, flag) in (0, 1)

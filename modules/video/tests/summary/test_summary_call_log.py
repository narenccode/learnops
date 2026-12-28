"""FR-V-06 (part), PRD B5.3: a real summary run logs its model call on a connection of its own."""

from typing import Any
from uuid import uuid4

import pytest

from media_storage.local import LocalStore
from video.summary import cli
from test_summary_step import (
    GOOD,
    LESSON,
    TARGET,
    WORDS,
    FakeDatabase,
    answer,
    put_transcript,
)

URL = "postgresql://u:hunter2@db.example.invalid/x"


class Rows(FakeDatabase):
    """Serves as the audit connection and as the call logger's: the logger only needs execute."""

    def __init__(self, fail_log: bool = False) -> None:
        super().__init__()
        self.logged: list[Any] = []
        self.fail_log = fail_log

    def execute(self, query: str, params: Any = None) -> "Rows":  # type: ignore[override]
        if "model_calls" in query:
            if self.fail_log:
                raise RuntimeError("s3cretvalue")
            self.logged.append(params)
            return self
        super().execute(query, params)
        return self

    def fetchone(self) -> tuple[Any, ...]:
        return (uuid4(),)


def real_run(store: LocalStore, connect: Any) -> int:
    return cli.main(
        [LESSON],
        store=store,
        now=lambda: "20261208T100000Z",
        connect=connect,
        log_calls=True,
    )


def test_a_real_run_logs_its_call_on_a_second_connection_and_no_text(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIDEO_DATABASE_URL", URL)
    put_transcript(store)
    answer(GOOD)
    connections: list[Rows] = []

    def connect(url: str) -> Rows:
        connections.append(Rows())
        return connections[-1]

    assert real_run(store, connect) == 0
    assert (
        len(connections) == 2
    )  # the audit entry's and the call log's: the log survives a rollback
    audit, log = connections
    assert len(log.logged) == 1 and "video_summary" in log.logged[0]
    assert WORDS not in repr(log.logged) and audit.logged == []
    assert store.exists(TARGET) and audit.closed and log.closed


def test_a_call_that_cannot_be_logged_writes_no_summary_and_shows_no_text(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("VIDEO_DATABASE_URL", URL)
    put_transcript(store)
    answer(GOOD)
    assert real_run(store, lambda url: Rows(fail_log=True)) == 2
    shown = capsys.readouterr().err
    assert "s3cretvalue" not in shown and "hunter2" not in shown
    assert not store.exists(TARGET)


def test_a_database_that_is_down_stops_before_the_model(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("VIDEO_DATABASE_URL", URL)
    put_transcript(store)
    fake = answer(GOOD)
    calls = {"n": 0}

    def connect(url: str) -> Rows:
        calls["n"] += 1
        if calls["n"] == 2:  # the audit connection works, the call log's does not
            raise ConnectionError("password=hunter2")
        return Rows()

    assert real_run(store, connect) == 2
    shown = capsys.readouterr().err
    assert "ConnectionError" in shown and "hunter2" not in shown
    assert fake.requests == [] and not store.exists(TARGET)

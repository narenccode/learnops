"""OPS-10: when the worker has a queue to read, and that a broken database does not stop it."""

import logging
import threading
from pathlib import Path
from typing import Any

import pytest

from video.config import Settings
from video.jobs.poll import make_poll
from video.worker import run_worker

SETTINGS = Settings.from_env({"VIDEO_WORKER_POLL_SECONDS": "0.02"})
URL = {"VIDEO_DATABASE_URL": "postgresql://db.invalid/x"}


def test_without_a_database_setting_there_is_no_queue() -> None:
    assert make_poll({}, SETTINGS, threading.Event()) is None


def test_an_object_store_runs_no_jobs() -> None:
    env = {
        **URL,
        "MEDIA_STORAGE": "s3",
        "MEDIA_S3_BUCKET": "b",
        "MEDIA_S3_ENDPOINT": "http://s3.invalid",
        "MEDIA_S3_ACCESS_KEY": "a",
        "MEDIA_S3_SECRET_KEY": "b",
    }
    assert make_poll(env, SETTINGS, threading.Event()) is None


def test_the_worker_keeps_running_after_a_failed_poll_and_logs_only_the_type(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A test that built the web app before this one turned propagation off (`configure_logging`), so
    # caplog on the root logger would see nothing: this test must not depend on the order it runs in.
    monkeypatch.setattr(logging.getLogger("video"), "propagate", True)
    stop, calls = threading.Event(), []

    def poll() -> None:
        calls.append(1)
        if len(calls) == 3:
            stop.set()
        raise RuntimeError("postgresql://s3cretvalue")

    with caplog.at_level(logging.ERROR, logger="video.worker"):
        run_worker(SETTINGS, stop, health_host="127.0.0.1", health_port=0, poll=poll)
    assert len(calls) == 3
    assert "s3cretvalue" not in caplog.text
    records: list[Any] = [r for r in caplog.records if r.name == "video.worker"]
    assert records and records[0].error_type == "RuntimeError"


def test_a_poll_recovers_stale_jobs_beyond_the_step_limit_and_obeys_stop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext

    from video.jobs import runner, store

    seen: list[float] = []
    stop = threading.Event()
    stop.set()
    monkeypatch.setattr(
        store.JobStore, "recover_stale", lambda self, age: seen.append(age) or 0
    )
    monkeypatch.setattr(
        runner, "run_one", lambda *args: pytest.fail("ran a job after stop")
    )
    poll = make_poll(URL, SETTINGS, stop, connect=lambda url: nullcontext(object()))
    assert poll is not None
    poll()
    assert seen and seen[0] > SETTINGS.step_timeout_seconds


def test_a_poll_touches_no_checkpoint_job_unless_the_flag_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext

    from video.checkpoints import jobs
    from video.jobs import store

    monkeypatch.setattr(store.JobStore, "recover_stale", lambda self, age: 0)
    monkeypatch.setattr(jobs, "recover_stale", lambda *a: pytest.fail("flag is off"))
    monkeypatch.setattr(jobs, "claim", lambda *a: pytest.fail("flag is off"))
    stop = threading.Event()
    poll = make_poll(URL, SETTINGS, stop, connect=lambda url: nullcontext(object()))
    assert poll is not None
    stop.set()
    poll()


def test_a_poll_with_the_flag_on_recovers_stale_checkpoint_jobs_and_runs_due_ones(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from contextlib import nullcontext

    from video.checkpoints import jobs
    from video.jobs import runner, store

    seen: list[tuple[str, float]] = []
    monkeypatch.setattr(store.JobStore, "recover_stale", lambda self, age: 0)
    monkeypatch.setattr(runner, "run_one", lambda *args: False)
    monkeypatch.setattr(jobs, "recover_stale", lambda db, age: seen.append(("r", age)))
    monkeypatch.setattr(
        jobs, "run_one", lambda *a, **k: seen.append(("run", 0)) or False
    )
    env = {
        **URL,
        "FEATURE_CHECKPOINTS": "true",
        "MEDIA_ROOT": str(tmp_path / "media"),
    }
    poll = make_poll(
        env, SETTINGS, threading.Event(), connect=lambda url: nullcontext(object())
    )
    assert poll is not None
    poll()
    assert [kind for kind, _ in seen] == ["r", "run"]
    assert seen[0][1] > SETTINGS.step_timeout_seconds

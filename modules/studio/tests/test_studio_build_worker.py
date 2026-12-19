"""FR-S-06, OPS-10: the worker takes build jobs from the queue, outside any web request.

The loop is tested with a stand-in for the work, so no database is needed; `make_work` is the one place
that turns the settings into real work (a database connection and the storage folder).
"""

import io
import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from studio.config import Settings
from studio.logs import configure_logging
from studio.worker import make_work, run_worker

SENTINEL = "sentinel-value-0042"  # stands for anything that must never reach a log


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


@contextmanager
def running(
    settings: Settings, work: Callable[[], bool] | None
) -> Iterator[tuple[threading.Event, threading.Thread]]:
    """A worker on its own thread, stopped and joined however the test ends: a test that fails must not
    leave a thread behind that keeps the whole run waiting."""
    stop = threading.Event()
    thread = threading.Thread(
        target=run_worker,
        args=(settings, stop),
        kwargs={"health_host": "127.0.0.1", "health_port": 0, "work": work},
        daemon=True,
    )
    thread.start()
    try:
        yield stop, thread
    finally:
        stop.set()
        thread.join(timeout=5)


def wait_for(condition: Callable[[], bool], seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    return condition()


def test_the_next_job_is_taken_at_once_and_the_worker_waits_only_when_the_queue_is_empty() -> (
    None
):
    settings = Settings.from_env(
        {"STUDIO_WORKER_POLL_SECONDS": "30"}
    )  # far longer than the test
    answers = [True, True, False]
    calls: list[float] = []

    def work() -> bool:
        calls.append(time.monotonic())
        return answers[len(calls) - 1] if len(calls) <= 3 else False

    with running(settings, work) as (stop, thread):
        assert wait_for(
            lambda: len(calls) >= 3
        ), "two busy answers must not each cost a 30 second wait"
        stop.set()
        thread.join(timeout=5)
        assert not thread.is_alive()  # the wait ends when the worker is told to stop
    assert len(calls) == 3  # after "no job" it waited, and was stopped while waiting


def test_a_failing_poll_is_logged_without_its_text_and_the_worker_goes_on(
    log_stream: io.StringIO,
) -> None:
    settings = Settings.from_env({"STUDIO_WORKER_POLL_SECONDS": "0.05"})
    calls: list[int] = []

    def work() -> bool:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError(f"the database said {SENTINEL}")
        return False

    with running(settings, work):
        assert wait_for(
            lambda: len(calls) >= 2
        ), "one failed poll must not end the worker"
    text = log_stream.getvalue()
    assert "build_poll_failed" in text and "RuntimeError" in text
    assert (
        SENTINEL not in text
    )  # the text of an error can hold an address or a password


def test_without_a_database_and_storage_there_is_no_work(tmp_path: Path) -> None:
    assert make_work(Settings.from_env({})) is None
    assert make_work(Settings.from_env({"STUDIO_STORAGE_ROOT": str(tmp_path)})) is None
    url = "postgresql://studio@127.0.0.1:1/studio"
    assert make_work(Settings.from_env({"STUDIO_DATABASE_URL": url})) is None


def test_a_worker_without_work_says_once_that_it_takes_no_jobs(
    log_stream: io.StringIO,
) -> None:
    settings = Settings.from_env({"STUDIO_WORKER_POLL_SECONDS": "0.05"})
    with running(settings, None):
        assert wait_for(lambda: "takes no jobs" in log_stream.getvalue())
        time.sleep(0.2)  # several polls later it has not said it again
    assert log_stream.getvalue().count("takes no jobs") == 1


def test_with_a_database_and_storage_the_worker_has_work(tmp_path: Path) -> None:
    settings = Settings.from_env(
        {
            "STUDIO_DATABASE_URL": "postgresql://studio@127.0.0.1:1/studio",
            "STUDIO_STORAGE_ROOT": str(tmp_path / "store"),
        }
    )
    assert callable(make_work(settings))  # nothing connects until the first poll


def test_an_unreachable_database_never_puts_its_address_or_password_in_the_log(
    tmp_path: Path, log_stream: io.StringIO
) -> None:
    settings = Settings.from_env(
        {
            "STUDIO_DATABASE_URL": f"postgresql://studio:{SENTINEL}@127.0.0.1:1/studio",
            "STUDIO_DATABASE_TIMEOUT_SECONDS": "1",
            "STUDIO_STORAGE_ROOT": str(tmp_path / "store"),
            "STUDIO_WORKER_POLL_SECONDS": "0.05",
        }
    )
    work = make_work(settings)
    assert work is not None
    with running(settings, work):
        assert wait_for(lambda: "build_poll_failed" in log_stream.getvalue())
    text = log_stream.getvalue()
    assert SENTINEL not in text and "127.0.0.1" not in text

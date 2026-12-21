"""FR-V-05, FR-V-06 (part), PRD B5.3: a real chapters or summary run logs every model call.

The shared helper `video.model_calls` sets up the call logger on a connection of its own, and only for
a real run. Outside a test run `model.run()` refuses to call a model without a logger.
"""

from typing import Any

from collections.abc import Iterator

import pytest
from model_interface import PostgresCallLogger
from model_interface.call_log import get_call_logger, is_test_run, reset_call_logger

from video import messages
from video.model_calls import CallLogError, model_calls_logged

SECRET = "hunter2"
URL = {"VIDEO_DATABASE_URL": f"postgresql://u:{SECRET}@db.example.invalid/x"}


@pytest.fixture(autouse=True)
def test_run(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    reset_call_logger()
    yield
    reset_call_logger()


class Connection:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_a_run_that_is_off_connects_to_nothing_and_sets_nothing_up() -> None:
    def never(url: str) -> Any:
        pytest.fail("connected although logging was off")

    with model_calls_logged(URL, never, enabled=False):
        assert not isinstance(get_call_logger(), PostgresCallLogger)


def test_in_a_test_run_logging_is_off_unless_asked_for() -> None:
    assert is_test_run()

    def never(url: str) -> Any:
        pytest.fail("connected in a test run")

    with model_calls_logged(URL, never):
        pass


def test_outside_a_test_run_logging_is_on_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LEARNOPS_ENV", raising=False)
    with pytest.raises(CallLogError, match="VIDEO_DATABASE_URL"):
        with model_calls_logged({}, lambda url: Connection()):
            pass


def test_without_a_database_address_nothing_is_connected() -> None:
    def never(url: str) -> Any:
        pytest.fail("connected without an address")

    with pytest.raises(CallLogError) as caught:
        with model_calls_logged({}, never, enabled=True):
            pass
    assert str(caught.value) == messages.CALL_LOG_NO_DATABASE


def test_a_database_that_is_down_shows_only_the_error_type() -> None:
    def down(url: str) -> Any:
        raise ConnectionError(f"password={SECRET} host=db.example.invalid")

    with pytest.raises(CallLogError) as caught:
        with model_calls_logged(URL, down, enabled=True):
            pass
    shown = str(caught.value)
    assert (
        "ConnectionError" in shown and SECRET not in shown and "db.example" not in shown
    )


def test_the_logger_is_the_postgres_one_inside_and_gone_after_and_the_connection_is_closed() -> (
    None
):
    connection = Connection()
    with model_calls_logged(URL, lambda url: connection, enabled=True):
        assert isinstance(get_call_logger(), PostgresCallLogger)
        assert not connection.closed
    assert connection.closed
    assert not isinstance(get_call_logger(), PostgresCallLogger)


def test_the_connection_is_closed_and_the_logger_dropped_when_the_run_fails() -> None:
    connection = Connection()
    with pytest.raises(RuntimeError):
        with model_calls_logged(URL, lambda url: connection, enabled=True):
            raise RuntimeError("the model step failed")
    assert connection.closed
    assert not isinstance(get_call_logger(), PostgresCallLogger)

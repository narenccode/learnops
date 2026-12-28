"""Log every model call of a real chapters or summary run (PRD B5.3, FR-V-05, FR-V-06).

Outside a test run `model.run()` refuses to call a model when no call logger is set, so a worker that
ran these steps without one could never finish them. `model_calls_logged` sets up the
`PostgresCallLogger` for the length of one run, on a connection of its own: the log is autocommit, so
the record of a failed call stays when the step's own transaction rolls back. The fields logged are
the provider, model, time, tokens and cost, never the prompt, the transcript or the answer.

The captions step does the same for speech calls in its own command (`captions/cli.py`).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from model_interface import PostgresCallLogger, configure_call_logger
from model_interface.call_log import is_test_run, reset_call_logger

from video import messages


class CallLogError(Exception):
    """The call log could not be set up. The text says what to do and holds no database detail."""


@contextmanager
def model_calls_logged(
    env: Mapping[str, str] | None,
    connect: Callable[[str], Any],
    *,
    enabled: bool | None = None,
) -> Iterator[None]:
    """Set up the call logger for one run. `enabled=None` means on, except in a test run, where the
    in-memory logger of the model interface is used instead."""
    on = (not is_test_run()) if enabled is None else enabled
    if not on:
        yield
        return
    env = os.environ if env is None else env
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if not url:
        raise CallLogError(messages.CALL_LOG_NO_DATABASE)
    try:
        connection = connect(url)
    except Exception as error:  # noqa: BLE001 - a driver's text can hold the address and password
        raise CallLogError(
            messages.CALL_LOG_DATABASE_DOWN.format(error=type(error).__name__)
        ) from None
    try:
        configure_call_logger(PostgresCallLogger(connection))
        yield
    finally:
        reset_call_logger()
        connection.close()

"""PostgresCallLogger without a database: the row it sends and how it fails (PRD B5.3).
The table itself is tested on PostgreSQL in test_postgres_call_log_db.py."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

import pytest

from model_interface import ModelError, PostgresCallLogger
from model_interface.call_log import CallRecord
from model_interface.postgres_log import INSERT

MODEL_META = {
    "provider": "local",
    "model": "m",
    "input_tokens": 12,
    "output_tokens": 3,
    "latency_ms": 40,
    "cost_estimate": 0.0,
    "prompt_version": "v1",
}
SPEECH_META = {
    "provider": "local",
    "model": "s",
    "duration_s": 61.5,
    "latency_ms": 900,
    "cost_estimate": None,
}


class Connection:
    def __init__(self, failure: Exception | None = None) -> None:
        self.failure = failure
        self.calls: list[tuple[str, Sequence[Any]]] = []
        self.id = uuid.uuid4()

    def execute(self, query: str, params: Sequence[Any] | None = None) -> Any:
        if self.failure is not None:
            raise self.failure
        self.calls.append((query, tuple(params or ())))
        row = (self.id,)

        class Cursor:
            def fetchone(self) -> tuple[uuid.UUID]:
                return row

        return Cursor()


def test_a_model_record_is_one_row_with_its_meta_and_its_id_is_kept() -> None:
    connection = Connection()
    logger = PostgresCallLogger(connection)
    assert logger.last_id is None
    logger.record(CallRecord("grade_draft", 1, "ok", MODEL_META))
    assert connection.calls == [
        (
            INSERT,
            ("model", "grade_draft", 1, "ok", "local", "m", 40, 0.0, 12, 3, "v1", None),
        )
    ]
    assert logger.last_id == connection.id


def test_a_speech_record_carries_no_tokens_or_prompt_whatever_the_meta_holds() -> None:
    connection = Connection()
    noisy = {**SPEECH_META, "input_tokens": 5, "prompt_version": "v9"}
    PostgresCallLogger(connection).record(
        CallRecord("transcribe", 2, "invalid_output", noisy, "speech")
    )
    ((_, params),) = connection.calls
    assert params == (
        "speech", "transcribe", 2, "invalid_output", "local", "s", 900, None, None, None, None, 61.5,
    )  # fmt: skip


def test_unknown_usage_stays_null_never_zero() -> None:
    connection = Connection()
    failed = {"provider": "local", "model": "m", "latency_ms": 7, "prompt_version": "v1",
              "input_tokens": None, "output_tokens": None, "cost_estimate": None}  # fmt: skip
    PostgresCallLogger(connection).record(
        CallRecord("grade_draft", 1, "provider_error", failed)
    )
    ((_, params),) = connection.calls
    assert params[7:10] == (None, None, None)


def test_only_metadata_is_sent_never_inputs_or_output() -> None:
    connection = Connection()
    meta = {
        **MODEL_META,
        "inputs": "a learner's private answer",
        "output": "private model text",
    }
    PostgresCallLogger(connection).record(CallRecord("grade_draft", 1, "ok", meta))
    assert "private" not in repr(connection.calls)


def test_a_row_that_cannot_be_written_raises_model_error_without_the_database_text() -> (
    None
):
    logger = PostgresCallLogger(
        Connection(OSError("could not connect to postgresql://user:pw@db/learnops"))
    )
    with pytest.raises(ModelError) as raised:
        logger.record(CallRecord("grade_draft", 1, "ok", MODEL_META))
    text = str(raised.value)
    assert "OSError" in text and "grade_draft" in text
    assert "pw" not in text and "postgresql://" not in text
    assert raised.value.__cause__ is None and raised.value.__suppress_context__
    assert logger.last_id is None

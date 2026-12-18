"""The call logger for shared.model_calls (PRD B5.3; grading design §5.2).

`PostgresCallLogger` inserts one row per attempt: the CallRecord's task, attempt, outcome and kind,
and the B5 meta fields. There is no column for inputs, prompts, model output, audio paths or
transcript text, so none can be stored. Usage that is not known stays NULL, never 0.

It takes the caller's connection and reads no environment, like `libs/audit_log`: each service
connects with its own restricted account. Give it an autocommit connection of its own, so a record
of a failed call is kept even when the caller's own transaction rolls back. A record that cannot be
written raises `ModelError` with the error type only (no database text), so `run()` and
`transcribe()` never return a result that was not logged.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol
from uuid import UUID

from . import messages
from .call_log import CallRecord
from .errors import ModelError

# Values are parameters, never part of the text. `created_at` is the database's own clock.
INSERT = (
    "INSERT INTO shared.model_calls (kind, task, attempt, outcome, provider, model, latency_ms, "
    "cost_estimate, input_tokens, output_tokens, prompt_version, duration_s) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id"
)


class Connection(Protocol):
    """What the logger needs from a database connection (a psycopg `Connection` fits)."""

    def execute(self, query: str, params: Sequence[Any] | None = None) -> Any: ...


def row(record: CallRecord) -> tuple[Any, ...]:
    """The INSERT's parameters. A model row never carries an audio length, a speech row never
    carries tokens or a prompt version, whatever the meta holds."""
    meta: Mapping[str, Any] = record.meta
    model = record.kind == "model"
    return (
        record.kind,
        record.task,
        record.attempt,
        record.outcome,
        meta.get("provider"),
        meta.get("model"),
        meta.get("latency_ms"),
        meta.get("cost_estimate"),
        meta.get("input_tokens") if model else None,
        meta.get("output_tokens") if model else None,
        meta.get("prompt_version") if model else None,
        None if model else meta.get("duration_s"),
    )


class PostgresCallLogger:
    """Writes each CallRecord to shared.model_calls on `connection`."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._last_id: UUID | None = None

    @property
    def last_id(self) -> UUID | None:
        """The id of the last row written: a consumer stores it with its result (for example
        grading's `draft_set.model_call_id`)."""
        return self._last_id

    def record(self, record: CallRecord) -> None:
        try:
            written = self._connection.execute(INSERT, row(record)).fetchone()
        except Exception as error:
            # `from None`: the database's text can hold a connection string or a value.
            raise ModelError(
                messages.CALL_NOT_LOGGED.format(
                    kind=record.kind, task=record.task, error=type(error).__name__
                )
            ) from None
        self._last_id = written[0]

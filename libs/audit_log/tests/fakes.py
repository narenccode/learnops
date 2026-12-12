"""A connection that only records what it is asked to run, so the writer is tested without a database."""

from collections.abc import Sequence
from typing import Any


class FakeConnection:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, Sequence[Any] | None]] = []
        self._error = error

    def execute(self, query: str, params: Sequence[Any] | None = None) -> object:
        if self._error is not None:
            raise self._error
        self.calls.append((query, params))
        return object()

"""GET /health (PRD OPS-03; design §6.1): status, version, whether the database answers, and how
many workers sent a heartbeat recently (`grading.worker_heartbeat`). No other data."""

from __future__ import annotations

import math
from typing import Any, Final, Protocol

from pydantic import BaseModel

RECENT_S: Final = 120  # proposed: the default job lease (GRADING_JOB_LEASE_S)
COUNT_RECENT: Final = (
    "SELECT count(*) FROM grading.worker_heartbeat "
    "WHERE last_seen > now() - make_interval(secs => %s)"
)


class DatabaseDown(Exception):
    """The database did not answer. Its error text is not kept: it can hold the address."""


class Heartbeats(Protocol):
    def recent_workers(self, within_s: int) -> int: ...


class Health(BaseModel):
    status: str
    service: str
    version: str
    database: str  # ok | unreachable | not_configured
    workers_recent: int | None


class PostgresHeartbeats:
    """One short read-only connection per check."""

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url, self._timeout = url, timeout_seconds

    def recent_workers(self, within_s: int) -> int:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c default_transaction_read_only=on -c statement_timeout={ms}",
            ) as conn:
                row: Any = conn.execute(COUNT_RECENT, (within_s,)).fetchone()
        except (psycopg.Error, OSError):
            raise DatabaseDown() from None
        return int(row[0])

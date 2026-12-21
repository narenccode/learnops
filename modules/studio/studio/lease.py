"""Keeping a worker's lease while one long step runs (PRD OPS-10)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg


@contextmanager
def kept(
    connection: psycopg.Connection[Any],
    renew_sql: str,
    job_id: UUID,
    worker_id: str,
    lease_seconds: float,
    *,
    log: logging.Logger,
    action: str,
    id_name: str,
) -> Iterator[None]:
    """Run `renew_sql` (lease seconds, job id, worker id) now and then while the block runs, so that a
    long step is not taken by another worker.

    A thread does it, because one step (reading a backup, the validator) can outlast a lease; a psycopg
    connection may be shared between threads. A worker that stops takes the thread with it, so its lease
    still runs out."""
    done = threading.Event()
    interval = lease_seconds * 0.33

    def renew() -> None:
        while not done.wait(interval):
            try:
                held = connection.execute(
                    renew_sql, (lease_seconds, job_id, worker_id)
                ).rowcount
            except psycopg.Error:
                log.warning(
                    f"{action}_lease_not_renewed",
                    extra={"action": action, id_name: str(job_id)},
                )
                return
            if held != 1:
                return  # another worker has it; the finish will record nothing

    keeper = threading.Thread(target=renew, daemon=True)
    keeper.start()
    try:
        yield
    finally:
        done.set()
        keeper.join()

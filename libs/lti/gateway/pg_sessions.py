"""Sessions in PostgreSQL (`shared.lti_session`), so a restart signs nobody out (ADR 0001 OI-06).

Used when `GATEWAY_DATABASE_URL` is set. Run the shared migrations first (`libs/db_migrate`).
One connection per call: simple, and it recovers by itself after a database restart.

Name and email are not stored: a session needs neither (B3 §10.1), so `GET /lti/session` does not
return them with this store.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from lti.gateway.routing import Tool
from lti.gateway.sessions import (
    IDLE_LIMIT_SECONDS,
    Session,
    SessionRefused,
    SessionStoreUnavailable,
    token_digest,
)
from lti.gateway.verifier import LaunchResult

_FORGET_IDLE = "DELETE FROM shared.lti_session WHERE last_seen < to_timestamp(%s)"
_CREATE = (
    "INSERT INTO shared.lti_session (token_digest, tool, launch, last_seen) "
    "VALUES (%s, %s, %s, to_timestamp(%s))"
)
# One statement, so a session cannot be revived between the check and the update.
_USE = (
    "UPDATE shared.lti_session SET last_seen = to_timestamp(%s) "
    "WHERE token_digest = %s AND last_seen >= to_timestamp(%s) RETURNING tool, launch"
)
_END = "DELETE FROM shared.lti_session WHERE token_digest = %s"


class PostgresSessionStore:
    def __init__(
        self,
        database_url: str,
        clock: Callable[[], float] = time.time,
        *,
        connect: Callable[..., Any] = psycopg.connect,
    ) -> None:
        self._url = database_url
        self._clock = clock
        self._connect = connect

    def _run(self, *statements: tuple[str, tuple[Any, ...]]) -> Any:
        """Run the statements in one transaction; return the first row of the last one, if any."""
        try:
            with self._connect(self._url, connect_timeout=5) as connection:
                for sql, params in statements:
                    cursor = connection.execute(sql, params)
                return cursor.fetchone() if cursor.description else None
        except psycopg.Error as error:
            # The driver's text can hold the address and its password: never pass it on.
            raise SessionStoreUnavailable(type(error).__name__) from None

    def create(self, launch: LaunchResult, tool: Tool) -> str:
        token = secrets.token_urlsafe(32)
        now = self._clock()
        stored = launch.model_dump(mode="json", exclude={"name", "email"})
        self._run(
            (_FORGET_IDLE, (now - IDLE_LIMIT_SECONDS,)),
            (_CREATE, (token_digest(token), tool.value, Jsonb(stored), now)),
        )
        return token

    def use(self, token: str) -> Session:
        now = self._clock()
        row = self._run((_USE, (now, token_digest(token), now - IDLE_LIMIT_SECONDS)))
        if row is None:
            raise SessionRefused("ended")
        return Session(LaunchResult.model_validate(row[1]), Tool(row[0]), now)

    def end(self, token: str) -> None:
        self._run((_END, (token_digest(token),)))

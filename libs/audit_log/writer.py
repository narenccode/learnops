"""Write one audit entry (PRD OPS-06).

The writer only inserts. It takes the caller's connection, so the entry joins the caller's transaction:
if the caller rolls back, the entry is gone with the change it describes, and if the insert fails the
caller sees `AuditError` and can stop before the change is kept. The writer reads no environment and
opens no connection: each module connects with its own restricted account (decision 0024 item 4).
"""

import json
from collections.abc import Sequence
from typing import Any, Protocol

from audit_log import messages
from audit_log.entry import AuditEntry, AuditError, check

# `occurred_at` is left to the database's own clock. Values are parameters, never part of the text.
INSERT = (
    "INSERT INTO shared.audit_log (module, actor, action, iss, lti_context_id, object_ids) "
    "VALUES (%s, %s, %s, %s, %s, %s::jsonb)"
)


class Connection(Protocol):
    """What the writer needs from a database connection (a psycopg `Connection` fits)."""

    def execute(self, query: str, params: Sequence[Any] | None = None) -> Any: ...


def record(connection: Connection, entry: AuditEntry) -> None:
    """Insert `entry` into `shared.audit_log` on `connection`.

    Raises `InvalidEntryError` before any database call if the entry breaks a rule, and `AuditError`
    (the error type only, no database text) if the insert fails.
    """
    check(entry)
    parameters = (
        entry.module,
        entry.actor,
        entry.action,
        entry.iss,
        entry.lti_context_id,
        json.dumps(dict(entry.object_ids), sort_keys=True, separators=(",", ":")),
    )
    try:
        connection.execute(INSERT, parameters)
    except Exception as error:
        # `from None`: the original error can hold a connection string or a value.
        raise AuditError(
            messages.WRITE_FAILED.format(error=type(error).__name__)
        ) from None

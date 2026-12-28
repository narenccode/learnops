"""Recording what the harness found when it restored a build (PRD FR-S-09, FR-S-06, OPS-06; design section 12
item 40).

The harness writes `restore-<build id>-<version>.json`; Studio reads it and the file that was restored.
The report holds no hash, so the caller gives the file and it must be the build's own: a result is never
recorded for a file Studio did not make (module rule 1).
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

import psycopg
from audit_log import AuditEntry, record
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from studio import messages

MAX_MESSAGE = 2000


class RestoreReport(BaseModel):
    """The harness's report; fields it adds later are ignored."""

    model_config = ConfigDict(extra="ignore", strict=True)

    build_id: str
    moodle_version: str = Field(min_length=1, max_length=20)
    outcome: Literal["passed", "failed"]
    message: str


class NotRecorded(Exception):
    """The report cannot be recorded for this build. The text is for the person at the terminal."""


def record_result(
    connection: psycopg.Connection[Any],
    build_id: UUID,
    report: RestoreReport | None,
    *,
    digest: str | None,
    write: bool,
) -> bool:
    """Set the build's restore result from `report`, or back to `pending` when `report` is None (undo).

    False when the build already says so. With `write` false nothing changes. The change and its audit
    entry are one transaction. `digest` is the SHA-256 of the restored file; it is checked for a report."""
    with connection.transaction():
        row = connection.execute(
            "SELECT state, mbz_sha256, restore_state, restore_result FROM studio.build "
            "WHERE id = %s FOR NO KEY UPDATE",
            (build_id,),
        ).fetchone()
        if row is None:
            raise NotRecorded(messages.RESTORE_NO_BUILD)
        state, sha256, restore_state, restore_result = row
        if state != "generated":
            raise NotRecorded(messages.RESTORE_NOT_GENERATED.format(state=state))
        if report is None:
            if restore_state == "pending":
                return False
            new_state, result = "pending", None
        else:
            if digest != sha256:
                raise NotRecorded(messages.RESTORE_OTHER_FILE)
            new_state = report.outcome
            result = {
                "moodle_version": report.moodle_version,
                "outcome": report.outcome,
                "message": report.message[:MAX_MESSAGE],
            }
            if restore_state == new_state and restore_result == result:
                return False
            if restore_state not in ("pending", new_state):
                raise NotRecorded(
                    messages.RESTORE_OTHER_OUTCOME.format(outcome=restore_state)
                )
        if not write:
            return True
        connection.execute(
            "UPDATE studio.build SET restore_state = %s, restore_result = %s WHERE id = %s",
            (new_state, None if result is None else Jsonb(result), build_id),
        )
        record(
            connection,
            AuditEntry(
                module="studio",
                actor="system:studio-cli",
                action="build.restore_result",
                object_ids={"build_id": str(build_id), "restore_state": new_state},
            ),
        )
    return True

"""The sandbox host's only database access: three functions (design 9.2.6). No table is read."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Claim:
    job_id: str
    token: str
    payload: dict[str, Any]
    lease_s: int


class SandboxDatabase:
    """`connection` is a psycopg connection in autocommit mode, as the sandbox role."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    def claim(self) -> Claim | None:
        row = self._connection.execute(
            "SELECT job_id, lease_token, payload, lease_s FROM grading.sandbox_claim()"
        ).fetchone()
        return Claim(str(row[0]), str(row[1]), row[2], int(row[3])) if row else None

    def extend(self, claim: Claim) -> bool:
        row = self._connection.execute(
            "SELECT grading.sandbox_extend(%s, %s)", [claim.job_id, claim.token]
        ).fetchone()
        return bool(row[0])

    def submit(
        self,
        claim: Claim,
        results: list[dict[str, Any]],
        clone_outcome: str,
        readme: dict[str, Any] | None,
        fingerprint: dict[str, Any] | None,
    ) -> str:
        row = self._connection.execute(
            "SELECT grading.sandbox_submit(%s, %s, %s::jsonb, %s, %s::jsonb, %s::jsonb)",
            [
                claim.job_id,
                claim.token,
                json.dumps(results),
                clone_outcome,
                None if readme is None else json.dumps(readme),
                None if fingerprint is None else json.dumps(fingerprint),
            ],
        ).fetchone()
        return str(row[0])

"""The build record of `studio build` (PRD FR-S-09, FR-S-11; the guide's decision of 20 December 2026).

Each `.mbz` the command writes belongs to a stored package version and has the same record a build asked
for in Studio has. The version is found by the package's content hash, so only a package that was uploaded
or saved in Studio is built. The command runs the build itself, with the worker's code, and holds the row
with a lease: a worker never takes it at the same time, and finishes it if the command dies.

Every function takes an open psycopg connection in autocommit mode.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from audit_log import AuditEntry, record
from media_storage.base import MediaStore, StorageError

from studio import builds
from studio.config import Settings

CLI_ISS = "urn:learnops:studio-cli"
CLI_SUB = "system:studio-cli"
CLI_BUILDS = "studio.cli_build"  # the view of migration 0004


@dataclass(frozen=True)
class StoredVersion:
    id: UUID
    package_id: UUID
    slug: str
    number: int
    storage_path: str
    content_hash: str


@dataclass(frozen=True)
class Outcome:
    build_id: UUID
    mbz_path: str | None  # None when the build failed or was lost
    mbz_sha256: str | None
    reasons: list[str]


def find_versions(
    connection: psycopg.Connection[Any], content_hash: str, package_id: UUID | None
) -> list[StoredVersion]:
    """The stored versions with this content, the newest one of each package."""
    rows = connection.execute(
        "SELECT DISTINCT ON (v.package_id) v.id, v.package_id, p.slug, v.version_no, "
        "v.storage_path, v.content_hash FROM studio.package_version v "
        "JOIN studio.package p ON p.id = v.package_id WHERE v.content_hash = %s "
        "AND (%s::uuid IS NULL OR v.package_id = %s::uuid) "
        "ORDER BY v.package_id, v.version_no DESC",
        (content_hash, package_id, package_id),
    ).fetchall()
    return [StoredVersion(*row) for row in rows]


def current_build(connection: psycopg.Connection[Any], version_id: UUID) -> UUID | None:
    """The newest generated full build of this version, or None."""
    row = connection.execute(
        "SELECT id FROM studio.build WHERE package_version_id = %s AND mode = 'full' "
        "AND state = 'generated' ORDER BY created_at DESC, id DESC LIMIT 1",
        (version_id,),
    ).fetchone()
    return None if row is None else row[0]


def build_and_record(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    settings: Settings,
    version: StoredVersion,
    *,
    worker_id: str,
    now: Callable[[], int],
) -> Outcome:
    """Write the build record and its audit entry, run the build, and say what came of it."""
    with connection.transaction():
        row = connection.execute(
            "INSERT INTO studio.cli_build (package_version_id, mode, requested_by_iss, requested_by_sub) "
            "VALUES (%s, 'full', %s, %s) RETURNING id",
            (version.id, CLI_ISS, CLI_SUB),
        ).fetchone()
        assert row is not None  # RETURNING always gives the inserted row
        build_id: UUID = row[0]
        # Taken in the same transaction, so no worker ever sees it queued.
        connection.execute(
            "UPDATE studio.cli_build SET state = 'running', claimed_by = %s, attempts = 1, "
            "lease_expires_at = now() + make_interval(secs => %s), heartbeat_at = now() "
            "WHERE id = %s",
            (worker_id, settings.worker_lease_seconds, build_id),
        )
        record(
            connection,
            AuditEntry(
                module="studio",
                actor=CLI_SUB,
                action="build.request",
                object_ids={
                    "package_id": str(version.package_id),
                    "version": version.number,
                    "build_id": str(build_id),
                    "mode": "full",
                },
            ),
        )
    job = builds.Job(
        id=build_id,
        mode="full",
        attempts=1,
        storage_path=version.storage_path,
        content_hash=version.content_hash,
        table=CLI_BUILDS,
    )
    builds.run_job(connection, store, settings, job, worker_id, now)
    state, path, digest, result = connection.execute(
        "SELECT state, mbz_path, mbz_sha256, result FROM studio.build WHERE id = %s",
        (build_id,),
    ).fetchone() or (None, None, None, None)
    if state != "generated":
        return Outcome(build_id, None, None, list((result or {}).get("messages", [])))
    return Outcome(build_id, path, digest, [])


def undo(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    build_id: UUID,
    *,
    write: bool,
) -> bool:
    """Delete a build this command made, and its file. False when there is no such build to delete: an
    unknown one, one asked for in Studio (FR-S-09 keeps those), or one that is queued or running. The
    database enforces the same: the account has no DELETE, INSERT or UPDATE right on studio.build,
    only the view and the function of migration 0004."""
    with connection.transaction():
        if not write:
            return (
                connection.execute(
                    "SELECT 1 FROM studio.cli_build WHERE id = %s "
                    "AND state IN ('generated', 'failed')",
                    (build_id,),
                ).fetchone()
                is not None
            )
        row = connection.execute(
            "SELECT deleted_path FROM studio.delete_cli_build(%s)", (build_id,)
        ).fetchone()
        if row is None:
            return False
        record(
            connection,
            AuditEntry(
                module="studio",
                actor=CLI_SUB,
                action="build.delete",
                object_ids={"build_id": str(build_id)},
            ),
        )
    # After the commit: a file no row refers to is harmless, a row without its file is not.
    if row[0] is not None:
        try:
            store.delete(row[0])
        except StorageError:
            pass
    return True

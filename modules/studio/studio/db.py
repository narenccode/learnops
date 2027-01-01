"""Studio's reads from PostgreSQL: the course link of a launch (PRD FR-S-10, SEC-02; B3 section 7).

`shared.course_link` is written only by `libs/lti` (design §12 item 27); Studio only reads it. The
connection is read-only for the whole session, so a mistake here cannot change a row, and a failed
database is a 503: a request is never allowed because the database could not answer. A slow database is
cut off by the server's `statement_timeout` and `connect_timeout`; a server that goes silent after
connecting is not cut off by the client in this version (review of #369), so the caller must not wait on it.
"""

import math
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

import psycopg
from audit_log import AuditEntry, AuditError, record
from fastapi import Request
from media_storage.base import MediaStore

from studio import messages
from studio.auth import AccessRefused
from studio.build_store import (
    HISTORY_PAGE,
    Build,
    BuildPage,
    find_build,
    list_builds,
    read_build_file,
    request_build,
)
from studio.course_access import CourseLink, CourseLinks
from studio.import_queue import ImportJob, find_import, request_import
from studio.package_store import (
    Author,
    Package,
    PackageStoreError,
    Version,
    create_package,
    export_version,
    find_package,
    list_packages,
    save_version,
)
from studio.package_zip import Limits
from studio.practice import store as practice_store
from studio.practice.store import Draft
from studio.validations import read_validation

# Parameters only: the issuer and the context id come from a session, but never go into the text.
FIND_COURSE_LINK = (
    "SELECT id FROM shared.course_link WHERE iss = %s AND lti_context_id = %s"
)


def read_only_connection(
    url: str, *, timeout_seconds: float
) -> "psycopg.Connection[Any]":
    """A connection that cannot write, with a limit on connecting and on each statement."""
    milliseconds = max(1, math.ceil(timeout_seconds * 1000))
    return psycopg.connect(
        url,
        autocommit=True,
        connect_timeout=max(1, math.ceil(timeout_seconds)),
        options=f"-c default_transaction_read_only=on -c statement_timeout={milliseconds}",
    )


def writable_connection(
    url: str, *, timeout_seconds: float
) -> "psycopg.Connection[Any]":
    """A connection for the routes that save: the same limits as the read-only one, and it can write.

    Only `PostgresPackages.create` and `PostgresPackages.save` use it, each inside a transaction of its
    own."""
    milliseconds = max(1, math.ceil(timeout_seconds * 1000))
    return psycopg.connect(
        url,
        autocommit=True,
        connect_timeout=max(1, math.ceil(timeout_seconds)),
        options=f"-c statement_timeout={milliseconds}",
    )


class PostgresCourseLinks:
    """`CourseLinks` on PostgreSQL. One short connection per lookup; no pool yet."""

    def __init__(self, connect: Callable[[], AbstractContextManager[Any]]) -> None:
        self._connect = connect

    def find(self, iss: str, context_id: str) -> CourseLink | None:
        try:
            with self._connect() as connection:
                row = connection.execute(FIND_COURSE_LINK, (iss, context_id)).fetchone()
        except (psycopg.Error, OSError):  # a timeout is an OSError too
            # The text of the error can hold the database address, so it is not kept.
            raise _down() from None
        if row is None:
            return None
        value = row[0] if len(row) == 1 else None
        if isinstance(value, uuid.UUID):
            value = str(value)
        if not isinstance(value, str) or not value:
            raise _down()
        return CourseLink(id=value)


class PostgresPackages:
    """The packages routes' source: the store's read functions on a read-only connection, and its
    writes on a connection of their own.

    One short connection per call, like `PostgresCourseLinks`. A database that cannot be reached, or that
    is cut off by the timeout, is `database_unavailable`; the text of the error can hold the database
    address, so it is not kept."""

    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Any]],
        store: MediaStore,
        connect_write: Callable[[], AbstractContextManager[Any]] | None = None,
    ) -> None:
        self._connect = connect
        self._connect_write = connect_write
        self._store = store

    def find(self, package_id: uuid.UUID) -> Package | None:
        with self._open() as connection:
            return find_package(connection, package_id)

    def validation_of(self, version_id: uuid.UUID) -> tuple[str, dict[str, Any] | None]:
        with self._open() as connection:
            return read_validation(connection, version_id)

    def of_course(self, course_link_id: uuid.UUID) -> list[Package]:
        with self._open() as connection:
            return list_packages(connection, course_link_id)

    def export(self, package: Package, destination: Path) -> Version:
        """Copy the current version of `package` to `destination`, checked against its hash."""
        with self._open() as connection:
            return export_version(
                connection, self._store, package.course_link_id, package.id, destination
            )

    def create(
        self,
        course_link_id: uuid.UUID,
        slug: str,
        folder: Path,
        author: Author,
        *,
        context_id: str,
        limits: Limits = Limits(),
    ) -> Package:
        """Store `folder` as version 1 of a new package, and write the audit entry in the same
        transaction (PRD OPS-06). If the entry cannot be written nothing is stored."""
        if self._connect_write is None:
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            )
        with self._open(self._connect_write) as connection:
            return create_package(
                connection,
                self._store,
                course_link_id,
                slug,
                folder,
                author,
                limits=limits,
                before_commit=_audit("package.create", author, context_id),
            )

    def save(
        self,
        course_link_id: uuid.UUID,
        package_id: uuid.UUID,
        folder: Path,
        author: Author,
        *,
        base_number: int,
        context_id: str,
        idnumber: str,
        limits: Limits = Limits(),
    ) -> Version:
        """Store `folder` as the next version of the package, if `base_number` is still its current
        version, and write the audit entry in the same transaction (PRD OPS-06). Content equal to the
        current version stores nothing and writes no entry. If the entry cannot be written nothing is
        stored."""
        if self._connect_write is None:
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            )
        with self._open(self._connect_write) as connection:
            return save_version(
                connection,
                self._store,
                course_link_id,
                package_id,
                folder,
                author,
                base_number=base_number,
                limits=limits,
                before_commit=_audit(
                    "package.save", author, context_id, {"idnumber": idnumber}
                ),
            )

    def request_build(
        self, package: Package, mode: str, author: Author, *, context_id: str
    ) -> tuple[Build, bool]:
        """Queue a build of the package's current version and write its audit entry (`build.request`,
        PRD OPS-06) in the same transaction; or return the one already queued or running (and False)
        without a second entry. If the entry cannot be written nothing is queued."""
        if self._connect_write is None or package.current is None:
            raise PackageStoreError(
                "database_unavailable", messages.BUILD_DATABASE_FAILED
            )
        number = package.current.number

        def audit(connection: "psycopg.Connection[Any]", build_id: uuid.UUID) -> None:
            entry = AuditEntry(
                module="studio",
                actor=author.sub,
                action="build.request",
                iss=author.iss,
                lti_context_id=context_id,
                object_ids={
                    "package_id": str(package.id),
                    "version": number,
                    "build_id": str(build_id),
                    "mode": mode,
                },
            )
            try:
                record(connection, entry)
            except AuditError:
                # The error holds no value or database text; the code says what happened.
                raise PackageStoreError(
                    "audit_failed", messages.BUILD_AUDIT_FAILED
                ) from None

        with self._open(self._connect_write) as connection:
            build_id, created = request_build(
                connection, package.current.id, mode, author, before_commit=audit
            )
        try:
            with self._open() as connection:
                built = find_build(connection, build_id)
        except PackageStoreError:
            # The build is queued: do not tell the author that nothing was queued.
            raise PackageStoreError(
                "read_failed", messages.BUILD_READBACK_FAILED
            ) from None
        if built is None:  # it was just committed, so this means the read failed
            raise PackageStoreError("read_failed", messages.BUILD_READBACK_FAILED)
        return built, created

    def request_import(
        self,
        course_link_id: uuid.UUID,
        slug: str,
        archive: Path,
        author: Author,
        *,
        context_id: str,
    ) -> uuid.UUID:
        """Keep the uploaded backup and queue its import for the worker, with its audit entry
        (`import.request`, PRD OPS-06) in the same transaction; the job's id."""
        if self._connect_write is None:
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            )

        def audit(connection: "psycopg.Connection[Any]", job_id: uuid.UUID) -> None:
            entry = AuditEntry(
                module="studio",
                actor=author.sub,
                action="import.request",
                iss=author.iss,
                lti_context_id=context_id,
                object_ids={"import_id": str(job_id)},
            )
            try:
                record(connection, entry)
            except AuditError:
                raise PackageStoreError(
                    "audit_failed", messages.IMPORT_AUDIT_FAILED
                ) from None

        with self._open(self._connect_write) as connection:
            return request_import(
                connection,
                self._store,
                course_link_id,
                slug,
                archive,
                author,
                context_id=context_id,
                before_commit=audit,
            )

    def find_import(self, import_id: uuid.UUID) -> ImportJob | None:
        with self._open() as connection:
            return find_import(connection, import_id)

    def request_practice_draft(
        self,
        package: Package,
        week: str,
        kind: str,
        count: int,
        author: Author,
        *,
        context_id: str,
    ) -> uuid.UUID:
        """Queue a draft of the package's current version for the worker, with its audit entry
        (`practice.request`, PRD OPS-06) in the same transaction: if the entry cannot be written, nothing
        is queued. The week is not looked up here; the worker says in a sentence if the package has no such
        week (heavy work stays out of the web request, OPS-10)."""
        if self._connect_write is None or package.current is None:
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            )
        with self._open(self._connect_write) as connection:
            with connection.transaction():
                draft_id = practice_store.create_draft(
                    connection,
                    package_id=package.id,
                    package_version_id=package.current.id,
                    week_slug=week,
                    kind=kind,
                    max_items=count,
                    requested_by=author,
                )
                entry = AuditEntry(
                    module="studio",
                    actor=author.sub,
                    action="practice.request",
                    iss=author.iss,
                    lti_context_id=context_id,
                    object_ids={
                        "package_id": str(package.id),
                        "version": package.current.number,
                        "draft_id": str(draft_id),
                        "week": week,
                        "kind": kind,
                    },
                )
                try:
                    record(connection, entry)
                except AuditError:
                    raise PackageStoreError(
                        "audit_failed", messages.PRACTICE_REQUEST_AUDIT_FAILED
                    ) from None
        return draft_id

    def review_practice_item(
        self,
        package: Package,
        draft_id: uuid.UUID,
        item_id: str,
        action: str,
        reviewer: Author,
        *,
        context_id: str,
        content: Any = None,
    ) -> Draft:
        """A mentor keeps, drops or edits one item of a draft, with its audit entry (`practice.keep`,
        `practice.drop`, `practice.edit`; PRD OPS-06) in the same transaction: if the entry cannot be written,
        the choice is not saved. The entry names the item, never its text. A refusal of the draft or the item
        is a `PracticeError` (`PracticeNotFound`, `PracticeConflict`) and writes nothing."""
        if action not in ("keep", "drop", "edit"):
            raise ValueError(f"not a review action: {action}")
        if (content is not None) and action != "edit":
            raise ValueError("only an edit takes content")
        if self._connect_write is None:
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            )
        with self._open(self._connect_write) as connection:
            with connection.transaction():
                if action == "edit":
                    draft = practice_store.edit_item(
                        connection, draft_id, item_id, content, reviewer
                    )
                else:
                    draft = practice_store.mark_item(
                        connection,
                        draft_id,
                        item_id,
                        "kept" if action == "keep" else "dropped",
                        reviewer,
                    )
                entry = AuditEntry(
                    module="studio",
                    actor=reviewer.sub,
                    action=f"practice.{action}",
                    iss=reviewer.iss,
                    lti_context_id=context_id,
                    object_ids={
                        "package_id": str(package.id),
                        "draft_id": str(draft.id),
                        "item": item_id,
                        "kind": draft.kind,
                        "week": draft.week_slug,
                    },
                )
                try:
                    record(connection, entry)
                except AuditError:
                    raise PackageStoreError(
                        "audit_failed", messages.PRACTICE_REVIEW_AUDIT_FAILED
                    ) from None
        return draft

    def list_practice_drafts(self, package_id: uuid.UUID) -> list[Draft]:
        with self._open() as connection:
            return practice_store.list_drafts(connection, package_id)

    def find_practice_draft(self, draft_id: uuid.UUID) -> Draft | None:
        with self._open() as connection:
            return practice_store.get_draft(connection, draft_id)

    def find_build(self, build_id: uuid.UUID) -> Build | None:
        with self._open() as connection:
            return find_build(connection, build_id)

    def builds_of(
        self,
        package_id: uuid.UUID,
        *,
        before: uuid.UUID | None = None,
        limit: int = HISTORY_PAGE,
    ) -> BuildPage:
        with self._open() as connection:
            return list_builds(connection, package_id, before=before, limit=limit)

    def export_build(self, build: Build, destination: Path) -> None:
        """Copy the file of a generated build to `destination`, checked against its hash."""
        read_build_file(self._store, build, destination)

    def _open(
        self, connect: Callable[[], AbstractContextManager[Any]] | None = None
    ) -> AbstractContextManager[Any]:
        try:
            return (connect or self._connect)()
        except (psycopg.Error, OSError):  # a timeout is an OSError too
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            ) from None


def _audit(
    action: str,
    author: Author,
    context_id: str,
    more: dict[str, str] | None = None,
) -> Callable[["psycopg.Connection[Any]", uuid.UUID, int], None]:
    """The hook of a save: the audit entry, written in the transaction of the version (OPS-06). It holds
    ids and the version number only, never text of the package. `more` adds ids of the thing saved,
    such as the idnumber of an activity (an identifier, not its text)."""

    def hook(
        connection: "psycopg.Connection[Any]", package_id: uuid.UUID, number: int
    ) -> None:
        entry = AuditEntry(
            module="studio",
            actor=author.sub,
            action=action,
            iss=author.iss,
            lti_context_id=context_id,
            object_ids={
                "package_id": str(package_id),
                "version": number,
                **(more or {}),
            },
        )
        try:
            record(connection, entry)
        except AuditError:
            # The error holds no value or database text; the code says what happened.
            raise PackageStoreError(
                "audit_failed", messages.STORE_AUDIT_FAILED
            ) from None

    return hook


def _down() -> AccessRefused:
    return AccessRefused(503, "database_unavailable", messages.DATABASE_DOWN)


def course_links_of(request: Request) -> CourseLinks:
    """The lookup of this service, for a route that needs the course of a package."""
    links: CourseLinks | None = request.app.state.course_links
    if links is None:
        raise AccessRefused(
            503, "database_not_configured", messages.DATABASE_NOT_CONFIGURED
        )
    return links

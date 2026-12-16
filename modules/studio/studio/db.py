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
from fastapi import Request
from media_storage.base import MediaStore

from studio import messages
from studio.auth import AccessRefused
from studio.course_access import CourseLink, CourseLinks
from studio.package_store import (
    Package,
    PackageStoreError,
    Version,
    export_version,
    find_package,
    list_packages,
)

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
    """The packages routes' source: the store's read functions on a read-only connection.

    One short connection per call, like `PostgresCourseLinks`. A database that cannot be reached, or that
    is cut off by the timeout, is `database_unavailable`; the text of the error can hold the database
    address, so it is not kept."""

    def __init__(
        self, connect: Callable[[], AbstractContextManager[Any]], store: MediaStore
    ) -> None:
        self._connect = connect
        self._store = store

    def find(self, package_id: uuid.UUID) -> Package | None:
        with self._open() as connection:
            return find_package(connection, package_id)

    def of_course(self, course_link_id: uuid.UUID) -> list[Package]:
        with self._open() as connection:
            return list_packages(connection, course_link_id)

    def export(self, package: Package, destination: Path) -> Version:
        """Copy the current version of `package` to `destination`, checked against its hash."""
        with self._open() as connection:
            return export_version(
                connection, self._store, package.course_link_id, package.id, destination
            )

    def _open(self) -> AbstractContextManager[Any]:
        try:
            return self._connect()
        except (psycopg.Error, OSError):  # a timeout is an OSError too
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            ) from None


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

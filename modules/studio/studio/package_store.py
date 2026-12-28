"""Packages and their versions: rows in PostgreSQL, one zip per version in the storage adapter.

PRD FR-S-02 and SEC-02; Studio design sections 3 and 5.

A version is the whole package folder as one zip made by `export_zip`, so the same content gives
the same bytes and `content_hash` is the SHA-256 of those bytes. The zip sits under a relative key
(never a path or address, PRD C-08) that holds the version number and the start of the hash, so two
saves that race can never overwrite each other's file.

Order of a save: the file first, then one database transaction (the version row and the package's
current version). If the database step fails the previous version stays current. A file left
behind by a failed save is never referenced, and is harmless; it is deleted only when the failure
is certain, because a failure at commit time can still have committed.

Every read and write names the course (`course_link_id`): a package of another course is "not
found", exactly like an unknown one, so the two cannot be told apart (SEC-02).

A caller can pass `before_commit` to a write: it runs inside the same transaction, after the rows are
inserted and before they are committed (the route uses it for the audit entry, PRD OPS-06). If it raises
`PackageStoreError` nothing is committed and the file is removed again, so a package is never stored
without its record.

Every function takes an open psycopg connection in autocommit mode.
"""

from __future__ import annotations

import datetime
import hashlib
import re
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
from contracts import ValidationConfig, ValidationReport
from media_storage.base import MediaStore, NotFoundError, StorageError
from psycopg import errors as pg_errors

from . import messages
from .package_zip import Limits, export_zip, import_zip

# The B1 slug form, as in the table's check. B1 gives a slug a pattern and no length (review of #432), so
# this adds none; a name the table's unique index cannot hold is refused when it is stored.
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_HASH_IN_KEY = 16
_CHUNK = 1024 * 1024


def valid_slug(slug: str) -> bool:
    return SLUG.fullmatch(slug) is not None


class PackageStoreError(Exception):
    """`code` is stable: bad_slug, slug_taken, version_conflict, not_found, storage_failed (also a
    stored zip that no longer matches its hash), database_unavailable (nothing was saved) or
    read_failed (it was saved, but reading it back failed). `message` is for the mentor (PRD UI-05)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Author:
    """The author as LTI knows them: a `sub` means nothing without its issuer. No name, no email."""

    iss: str
    sub: str

    def __post_init__(self) -> None:
        if not (self.iss and self.sub):
            raise ValueError("an author needs an issuer and a subject")


@dataclass(frozen=True)
class Version:
    id: UUID
    package_id: UUID
    number: int
    content_hash: str
    storage_path: str
    author: Author
    created_at: datetime.datetime


@dataclass(frozen=True)
class Package:
    id: UUID
    course_link_id: UUID
    slug: str
    created_at: datetime.datetime
    current: Version | None


def version_key(package_id: UUID, number: int, content_hash: str) -> str:
    return f"packages/{package_id}/v{number}-{content_hash[:_HASH_IN_KEY]}.zip"


# -- writing -------------------------------------------------------------------------------


def store_first_version(
    store: MediaStore, folder: Path, limits: Limits
) -> tuple[UUID, str, str]:
    """Write `folder` to the storage as version 1 of a new package id: the id, the file's SHA-256 and its
    key. No row refers to it yet; `forget_stored` removes it if none will."""
    with tempfile.TemporaryDirectory() as temp:
        archive, digest = _zip(folder, Path(temp), limits)
        package_id = uuid4()
        key = version_key(package_id, 1, digest)
        _put(store, key, archive)
    return package_id, digest, key


def forget_stored(store: MediaStore, key: str) -> None:
    """Delete a file that no row refers to; a failure to delete is not worth reporting."""
    _forget(store, key)


def create_package(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    course_link_id: UUID,
    slug: str,
    folder: Path,
    author: Author,
    *,
    limits: Limits = Limits(),
    before_commit: Callable[[psycopg.Connection[Any], UUID, int], None] | None = None,
) -> Package:
    """A new package of the course, with `folder` as its version 1.

    `before_commit(connection, package_id, 1)` runs in the transaction, after the inserts."""
    if not valid_slug(slug):
        raise PackageStoreError("bad_slug", messages.STORE_SLUG_BAD)
    package_id, digest, key = store_first_version(store, folder, limits)
    written = False  # the whole transaction body ran; only COMMIT is left
    try:
        with connection.transaction():
            connection.execute(
                "INSERT INTO studio.package (id, course_link_id, slug) VALUES (%s, %s, %s)",
                (package_id, course_link_id, slug),
            )
            _insert_version(connection, package_id, 1, digest, key, author)
            if before_commit is not None:
                before_commit(connection, package_id, 1)
            written = True
    except PackageStoreError:
        # The hook refused before the commit: nothing was committed.
        _forget(store, key)
        raise
    except pg_errors.UniqueViolation:
        _forget(store, key)  # nothing was committed
        raise PackageStoreError("slug_taken", messages.STORE_SLUG_TAKEN) from None
    except pg_errors.ForeignKeyViolation:
        _forget(store, key)
        raise PackageStoreError("not_found", messages.STORE_NOT_FOUND) from None
    except pg_errors.ProgramLimitExceeded:
        # A name too long for the unique index (about 2.7 kB that does not compress). Nothing was
        # committed, and it is the name that is wrong, not the database.
        _forget(store, key)
        raise PackageStoreError("bad_slug", messages.STORE_SLUG_BAD) from None
    except psycopg.Error:
        if not written:
            _forget(
                store, key
            )  # the transaction rolled back: no row refers to the file
        # An error while COMMIT itself ran may have committed (the connection was lost after the
        # server wrote it). Then the row exists and needs its file, so the file stays: an orphan
        # file is harmless, a committed package without its file is not.
        raise PackageStoreError(
            "database_unavailable", messages.STORE_DATABASE_FAILED
        ) from None
    try:
        package = get_package(connection, course_link_id, package_id)
    except PackageStoreError:
        # It is committed: do not tell the author that nothing was saved.
        raise PackageStoreError("read_failed", messages.STORE_READBACK_FAILED) from None
    assert package is not None  # it was just committed
    return package


def save_version(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    course_link_id: UUID,
    package_id: UUID,
    folder: Path,
    author: Author,
    *,
    base_number: int,
    limits: Limits = Limits(),
    before_commit: Callable[[psycopg.Connection[Any], UUID, int], None] | None = None,
) -> Version:
    """The next version of a package, made from `folder`.

    `base_number` is the version the author opened. If someone saved since, nothing is stored
    (`version_conflict`). Content equal to the current version stores nothing and returns the
    current version, so an autosave cannot pile up identical versions.

    `before_commit(connection, package_id, number)` runs in the transaction, after the new version is
    inserted, and only for a new version: a save that changed nothing writes nothing, so it has no audit
    entry either. If it raises, nothing is committed and the stored file is removed again."""
    stored_key: str | None = None
    written = False  # the whole transaction body ran; only COMMIT is left
    with tempfile.TemporaryDirectory() as temp:
        archive, digest = _zip(folder, Path(temp), limits)
        try:
            with connection.transaction():
                # Lock the package row alone, then read its current version. Locking inside a join
                # would make a writer that waited re-check the join against the old version and
                # find nothing, so it would be told "not found" instead of "someone saved".
                locked = connection.execute(
                    "SELECT current_version_id FROM studio.package "
                    "WHERE id = %s AND course_link_id = %s FOR UPDATE",
                    (package_id, course_link_id),
                ).fetchone()
                row = (
                    None
                    if locked is None or locked[0] is None
                    else connection.execute(
                        "SELECT version_no, content_hash FROM studio.package_version "
                        "WHERE id = %s",
                        (locked[0],),
                    ).fetchone()
                )
                if row is None:
                    raise PackageStoreError("not_found", messages.STORE_NOT_FOUND)
                current_number, current_hash = row
                if current_number != base_number:
                    raise PackageStoreError("version_conflict", messages.STORE_CONFLICT)
                if current_hash == digest:
                    number = current_number
                else:
                    number = current_number + 1
                    key = version_key(package_id, number, digest)
                    _put(store, key, archive)
                    stored_key = key
                    _insert_version(
                        connection,
                        package_id,
                        number,
                        digest,
                        key,
                        author,
                        current=True,
                    )
                    if before_commit is not None:
                        before_commit(connection, package_id, number)
                written = True
        except PackageStoreError:
            if stored_key is not None:
                _forget(store, stored_key)  # the hook refused: nothing was committed
            raise
        except pg_errors.UniqueViolation:
            if stored_key is not None:
                _forget(store, stored_key)  # nothing was committed
            raise PackageStoreError(
                "version_conflict", messages.STORE_CONFLICT
            ) from None
        except psycopg.Error:
            if stored_key is not None and not written:
                _forget(
                    store, stored_key
                )  # the transaction rolled back: no row refers to the file
            # An error while COMMIT itself ran may have committed (the connection was lost after the
            # server wrote it). Then the version exists and needs its file, so the file stays: an orphan
            # file is harmless, a committed version without its file is not.
            raise PackageStoreError(
                "database_unavailable", messages.STORE_DATABASE_FAILED
            ) from None
    try:
        version = _find_version(connection, course_link_id, package_id, number)
    except PackageStoreError:
        raise PackageStoreError("read_failed", messages.STORE_READBACK_FAILED) from None
    assert version is not None  # it is the current version, just read under the lock
    return version


# -- reading -------------------------------------------------------------------------------

_PACKAGE_SELECT = (
    "SELECT p.id, p.course_link_id, p.slug, p.created_at, "
    "v.id, v.version_no, v.content_hash, v.storage_path, v.author_iss, v.author_sub, v.created_at "
    "FROM studio.package p LEFT JOIN studio.package_version v ON v.id = p.current_version_id "
)


def get_package(
    connection: psycopg.Connection[Any], course_link_id: UUID, package_id: UUID
) -> Package | None:
    """None both for an unknown package and for another course's."""
    with _database():
        row = connection.execute(
            _PACKAGE_SELECT + "WHERE p.id = %s AND p.course_link_id = %s",
            (package_id, course_link_id),
        ).fetchone()
    return None if row is None else _package(row)


def find_package(
    connection: psycopg.Connection[Any], package_id: UUID
) -> Package | None:
    """The package whatever its course, or None for an unknown id.

    Only for a caller that then checks the course itself (FR-S-10): the routes answer 403 for another
    course's package and 404 for an unknown one (design section 6). Everything else uses `get_package`,
    which cannot tell the two apart."""
    with _database():
        row = connection.execute(
            _PACKAGE_SELECT + "WHERE p.id = %s", (package_id,)
        ).fetchone()
    return None if row is None else _package(row)


def list_packages(
    connection: psycopg.Connection[Any], course_link_id: UUID
) -> list[Package]:
    with _database():
        rows = connection.execute(
            _PACKAGE_SELECT + "WHERE p.course_link_id = %s ORDER BY p.slug",
            (course_link_id,),
        ).fetchall()
    return [_package(row) for row in rows]


def export_version(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    course_link_id: UUID,
    package_id: UUID,
    destination: Path,
    *,
    number: int | None = None,
) -> Version:
    """Copy a stored version (the current one by default) to `destination` as a zip."""
    version = _wanted(connection, course_link_id, package_id, number)
    _get_checked(store, version, destination)
    return version


def unpack_version(
    connection: psycopg.Connection[Any],
    store: MediaStore,
    course_link_id: UUID,
    package_id: UUID,
    target: Path,
    *,
    number: int | None = None,
    limits: Limits = Limits(),
    config: ValidationConfig | None = None,
) -> ValidationReport:
    """Unpack a stored version into the new or empty folder `target` and validate it (B1)."""
    version = _wanted(connection, course_link_id, package_id, number)
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "version.zip"
        _get_checked(store, version, archive)
        return import_zip(archive, target, limits=limits, config=config)


# -- helpers -------------------------------------------------------------------------------


@contextmanager
def _database() -> Iterator[None]:
    try:
        yield
    except psycopg.Error:
        raise PackageStoreError(
            "database_unavailable", messages.STORE_DATABASE_FAILED
        ) from None


def content_hash_of(folder: Path, limits: Limits = Limits()) -> str:
    """The `content_hash` a version made from `folder` has. `ZipRefused` passes through."""
    with tempfile.TemporaryDirectory() as temp:
        return _zip(folder, Path(temp), limits)[1]


def _zip(folder: Path, temp: Path, limits: Limits) -> tuple[Path, str]:
    """The folder as a zip in `temp`, and its SHA-256. `ZipRefused` passes through."""
    archive = temp / "package.zip"
    export_zip(folder, archive, limits=limits)
    digest = hashlib.sha256()
    with archive.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return archive, digest.hexdigest()


def _put(store: MediaStore, key: str, archive: Path) -> None:
    try:
        store.put_file(key, archive)
    except StorageError:
        raise PackageStoreError(
            "storage_failed", messages.STORE_STORAGE_FAILED
        ) from None


def _get(store: MediaStore, key: str, destination: Path) -> None:
    try:
        store.get_file(key, destination)
    except (NotFoundError, StorageError):
        raise PackageStoreError(
            "storage_failed", messages.STORE_STORAGE_FAILED
        ) from None


def _get_checked(store: MediaStore, version: Version, destination: Path) -> None:
    read_stored_zip(store, version.storage_path, version.content_hash, destination)


def read_stored_zip(
    store: MediaStore, storage_path: str, content_hash: str, destination: Path
) -> None:
    """Copy a stored version to `destination` and check it against the hash saved with it.

    A zip changed or damaged on disk is never handed out: it is removed from `destination` and the
    error is `storage_failed`, so nothing downstream reads it as the mentor's upload. The build worker
    reads a version this way too, by the path and hash its job row carries."""
    _get(store, storage_path, destination)
    digest = hashlib.sha256()
    with destination.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    if digest.hexdigest() != content_hash:
        destination.unlink()
        raise PackageStoreError("storage_failed", messages.STORE_CONTENT_CHANGED)


def _forget(store: MediaStore, key: str) -> None:
    """Delete a file that no row refers to; a failure to delete is not worth reporting."""
    try:
        store.delete(key)
    except StorageError:
        pass


def _insert_version(
    connection: psycopg.Connection[Any],
    package_id: UUID,
    number: int,
    digest: str,
    key: str,
    author: Author,
    *,
    current: bool = True,
) -> None:
    row = connection.execute(
        "INSERT INTO studio.package_version "
        "(package_id, version_no, content_hash, storage_path, author_iss, author_sub) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (package_id, number, digest, key, author.iss, author.sub),
    ).fetchone()
    assert row is not None  # INSERT ... RETURNING always returns the row
    if current:
        connection.execute(
            "UPDATE studio.package SET current_version_id = %s WHERE id = %s",
            (row[0], package_id),
        )


def _wanted(
    connection: psycopg.Connection[Any],
    course_link_id: UUID,
    package_id: UUID,
    number: int | None,
) -> Version:
    if number is None:
        package = get_package(connection, course_link_id, package_id)
        version = None if package is None else package.current
    else:
        version = _find_version(connection, course_link_id, package_id, number)
    if version is None:
        raise PackageStoreError("not_found", messages.STORE_NOT_FOUND)
    return version


def _find_version(
    connection: psycopg.Connection[Any],
    course_link_id: UUID,
    package_id: UUID,
    number: int,
) -> Version | None:
    with _database():
        row = connection.execute(
            "SELECT v.id, v.package_id, v.version_no, v.content_hash, v.storage_path, "
            "v.author_iss, v.author_sub, v.created_at FROM studio.package_version v "
            "JOIN studio.package p ON p.id = v.package_id "
            "WHERE v.package_id = %s AND v.version_no = %s AND p.course_link_id = %s",
            (package_id, number, course_link_id),
        ).fetchone()
    if row is None:
        return None
    return Version(
        row[0], row[1], row[2], row[3], row[4], Author(row[5], row[6]), row[7]
    )


def _package(row: tuple[Any, ...]) -> Package:
    package_id, link_id, slug, created = row[:4]
    current = None
    if row[4] is not None:
        current = Version(
            row[4], package_id, row[5], row[6], row[7], Author(row[8], row[9]), row[10]
        )
    return Package(package_id, link_id, slug, created, current)

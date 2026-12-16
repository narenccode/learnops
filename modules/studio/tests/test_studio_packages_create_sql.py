"""FR-S-02, SEC-02, OPS-06: creating a package against PostgreSQL 16 and the storage folder (design section 6).

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py).
They show what the fakes in test_studio_packages_create.py cannot: that the package, its first version and
its audit entry are one transaction, that a failed audit entry leaves nothing behind (no row and no file),
and that reading through the same service still sees what was written. Test data only.
"""

from __future__ import annotations

import io
import logging
import secrets
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from media_storage.local import LocalStore
from test_package_store import folder
from test_studio_migration import ISS, URL, needs_database

from studio import messages
from studio.auth import SESSION_COOKIE, AccessRefused, Principal
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Author, PackageStoreError, create_package
from studio.package_zip import export_zip
from studio.web import create_app

BASE_URL = "https://gateway.example.test"
CSRF = secrets.token_hex(16)  # made up for each run
HEADERS = {"X-LearnOps-CSRF": CSRF, "Origin": BASE_URL}
LONG_SUB = "s" * 300  # longer than an audit entry allows


class Sessions:
    def __init__(self) -> None:
        self.people = {
            "mentor-a": Principal(
                iss=ISS,
                sub="user-7",
                role="mentor",
                context_id="42",
                context_title=None,
                csrf_token=CSRF,
            ),
            "long-sub": Principal(
                iss=ISS,
                sub=LONG_SUB,
                role="mentor",
                context_id="42",
                context_title=None,
                csrf_token=CSRF,
            ),
        }

    def session(self, cookie: str) -> Principal:
        if cookie not in self.people:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        return self.people[cookie]


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.root = tmp_path / "store"
        self.link = course(db, 42)
        settings = Settings.from_env(
            {
                "STUDIO_DATABASE_URL": URL,
                "STUDIO_STORAGE_ROOT": str(self.root),
                "GATEWAY_BASE_URL": BASE_URL,
            }
        )
        self.client = TestClient(
            create_app(settings, sessions=Sessions()), raise_server_exceptions=False
        )

    def zip_of(self, name: str = "src", change: str = "") -> bytes:
        archive = self.tmp_path / f"{name}.zip"
        export_zip(folder(self.tmp_path, name, change), archive)
        return archive.read_bytes()

    def post(self, who: str, slug: str, body: bytes) -> Any:
        self.client.cookies.set(SESSION_COOKIE, who)
        return self.client.post(
            f"/api/packages?slug={slug}", content=body, headers=HEADERS
        )

    def stored_zips(self) -> list[Path]:
        return sorted(self.root.rglob("*.zip")) if self.root.exists() else []


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path, log_stream: io.StringIO) -> World:
    return World(db, course, tmp_path)


def count(db: Any, table: str) -> int:
    row = db.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 - a fixed name
    assert row is not None
    return int(row[0])


def names(content: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(content)) as handle:
        return sorted(handle.namelist())


@needs_database
def test_a_created_package_is_listed_and_its_zip_comes_back(world: World) -> None:
    body = world.zip_of()
    response = world.post("mentor-a", "build-ai", body)
    assert response.status_code == 201
    created = response.json()
    assert created["slug"] == "build-ai" and created["current"]["number"] == 1

    listed = world.client.get("/api/packages").json()["packages"]
    assert [p["id"] for p in listed] == [created["id"]]
    exported = world.client.get(f"/api/packages/{created['id']}/export")
    assert exported.status_code == 200
    assert names(exported.content) == names(body)
    assert count(world.db, "studio.package") == 1
    assert count(world.db, "studio.package_version") == 1
    assert len(world.stored_zips()) == 1


@needs_database
def test_the_audit_entry_is_written_with_the_package(world: World) -> None:
    created = world.post("mentor-a", "build-ai", world.zip_of()).json()
    rows = world.db.execute(
        "SELECT module, actor, action, iss, lti_context_id, object_ids FROM shared.audit_log"
    ).fetchall()
    assert len(rows) == 1
    module, actor, action, iss, context_id, object_ids = rows[0]
    assert (module, actor, action, iss, context_id) == (
        "studio",
        "user-7",
        "package.create",
        ISS,
        "42",
    )
    assert object_ids == {"package_id": created["id"], "version": 1}


@needs_database
def test_a_slug_that_is_taken_is_a_409_and_adds_nothing(world: World) -> None:
    assert world.post("mentor-a", "build-ai", world.zip_of()).status_code == 201
    again = world.post("mentor-a", "build-ai", world.zip_of("other", "changed"))
    assert again.status_code == 409
    assert again.json()["error"] == "slug_taken"
    assert count(world.db, "studio.package") == 1
    assert count(world.db, "studio.package_version") == 1
    assert count(world.db, "shared.audit_log") == 1  # the failed one wrote none
    assert len(world.stored_zips()) == 1  # and its file was removed again


@needs_database
def test_an_audit_entry_that_cannot_be_written_stores_nothing(world: World) -> None:
    response = world.post("long-sub", "build-ai", world.zip_of())
    assert response.status_code == 503
    assert response.json()["error"] == "audit_failed"
    assert LONG_SUB not in response.text
    assert count(world.db, "studio.package") == 0
    assert count(world.db, "studio.package_version") == 0
    assert count(world.db, "shared.audit_log") == 0
    assert world.stored_zips() == []  # the file made before the transaction is removed


@needs_database
def test_the_same_zip_twice_under_two_slugs_makes_two_packages(world: World) -> None:
    body = world.zip_of()
    assert world.post("mentor-a", "one", body).status_code == 201
    assert world.post("mentor-a", "two", body).status_code == 201
    assert count(world.db, "studio.package") == 2
    assert count(world.db, "shared.audit_log") == 2


# --- the hook of the store: what the route uses --------------------------------------------------


@needs_database
def test_the_hook_runs_inside_the_transaction_with_the_new_package(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    seen: list[tuple[UUID, int, int]] = []

    def hook(connection: Any, package_id: UUID, number: int) -> None:
        row = connection.execute("SELECT count(*) FROM studio.package").fetchone()
        seen.append(
            (package_id, number, int(row[0]))
        )  # the row is already visible here

    package = create_package(
        db,
        store,
        link,
        "hooked",
        folder(tmp_path),
        Author(iss=ISS, sub="u"),
        before_commit=hook,
    )
    assert seen == [(package.id, 1, 1)]


@needs_database
def test_a_hook_that_refuses_rolls_back_and_removes_the_file(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")

    def refuse(connection: Any, package_id: UUID, number: int) -> None:
        raise PackageStoreError("audit_failed", messages.STORE_AUDIT_FAILED)

    with pytest.raises(PackageStoreError) as caught:
        create_package(
            db,
            store,
            link,
            "hooked",
            folder(tmp_path),
            Author(iss=ISS, sub="u"),
            before_commit=refuse,
        )
    assert caught.value.code == "audit_failed"
    assert count(db, "studio.package") == 0
    assert count(db, "studio.package_version") == 0
    assert list((tmp_path / "store").rglob("*.zip")) == []


@needs_database
def test_a_hook_that_fails_with_a_database_error_is_a_database_unavailable(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")

    def broken(connection: Any, package_id: UUID, number: int) -> None:
        connection.execute("SELECT * FROM studio.no_such_table")

    with pytest.raises(PackageStoreError) as caught:
        create_package(
            db,
            store,
            link,
            "hooked",
            folder(tmp_path),
            Author(iss=ISS, sub="u"),
            before_commit=broken,
        )
    assert caught.value.code == "database_unavailable"
    assert count(db, "studio.package") == 0

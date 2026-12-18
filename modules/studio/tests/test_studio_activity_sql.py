"""FR-S-01, FR-S-02, OPS-06: saving one activity against PostgreSQL 16 and the storage folder (design section 6).

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py).
They show what the fakes in test_studio_activity_save_web.py cannot: that the new version and its audit entry are
one transaction, that a stale `base` and a failed audit entry leave nothing behind (no row and no file),
that identical text stores nothing, and that of two saves from the same version exactly one wins.
Test data only.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from media_storage.local import LocalStore
from test_package_store import folder
from test_studio_activity_save_web import GUIDE, TEXT, files_of
from test_studio_migration import ISS, needs_database
from test_studio_packages_create_sql import (  # noqa: F401  (fixtures and helpers, used by name)
    BASE_URL,
    HEADERS,
    Account,
    CommitLost,
    Sessions,
    World,
    count,
    documented_grants,
    log_stream,
)

from studio import messages
from studio.auth import SESSION_COOKIE
from studio.config import Settings
from studio.package_store import Author, PackageStoreError, create_package, save_version
from studio.package_zip import export_zip
from studio.web import create_app


@pytest.fixture
def world(
    db: Any,
    course: Any,
    tmp_path: Path,
    log_stream: Any,  # noqa: F811
) -> World:
    return World(db, course, tmp_path)


def create(world: World) -> str:
    response = world.post("mentor-a", "build-ai", world.zip_of())
    assert response.status_code == 201
    return str(response.json()["id"])


def put(
    world: World,
    package_id: str,
    text: str = TEXT,
    *,
    base: int = 1,
    who: str = "mentor-a",
    client: TestClient | None = None,
) -> Any:
    chosen = client or world.client
    chosen.cookies.set(SESSION_COOKIE, who)
    return chosen.put(
        f"/api/packages/{package_id}/activities/wk-01-guide?base={base}",
        content=text.encode("utf-8"),
        headers=HEADERS,
    )


def current_files(world: World, package_id: str) -> dict[str, bytes]:
    response = world.client.get(f"/api/packages/{package_id}/export")
    assert response.status_code == 200
    return files_of(response.content)


@needs_database
def test_a_saved_activity_is_a_new_version_with_only_that_text_changed(
    world: World,
) -> None:
    package_id = create(world)
    before = current_files(world, package_id)
    response = put(world, package_id)
    assert response.status_code == 200
    assert response.json()["version"]["number"] == 2
    assert response.json()["changed"] is True
    after = current_files(world, package_id)
    assert after[GUIDE] == TEXT.encode("utf-8")
    assert {k: v for k, v in after.items() if k != GUIDE} == {
        k: v for k, v in before.items() if k != GUIDE
    }
    assert count(world.db, "studio.package_version") == 2
    assert len(world.stored_zips()) == 2  # the first version is kept


@needs_database
def test_the_audit_entry_of_a_save_is_written_with_the_version(world: World) -> None:
    package_id = create(world)
    put(world, package_id)
    rows = world.db.execute(
        "SELECT module, actor, action, iss, lti_context_id, object_ids "
        "FROM shared.audit_log ORDER BY id"
    ).fetchall()
    assert [row[2] for row in rows] == ["package.create", "package.save"]
    module, actor, action, iss, context_id, object_ids = rows[1]
    assert (module, actor, iss, context_id) == ("studio", "user-7", ISS, "42")
    assert object_ids == {
        "package_id": package_id,
        "version": 2,
        "idnumber": "wk-01-guide",
    }


@needs_database
def test_the_same_text_again_stores_nothing_and_writes_no_audit_entry(
    world: World,
) -> None:
    package_id = create(world)
    assert put(world, package_id).json()["version"]["number"] == 2
    again = put(world, package_id, base=2)
    assert again.status_code == 200
    assert again.json()["version"]["number"] == 2
    assert again.json()["changed"] is False
    assert count(world.db, "studio.package_version") == 2
    assert count(world.db, "shared.audit_log") == 2  # create and the first save
    assert len(world.stored_zips()) == 2


@needs_database
def test_a_text_equal_to_the_stored_one_is_not_a_change_even_for_the_first_save(
    world: World,
) -> None:
    package_id = create(world)
    stored = current_files(world, package_id)[GUIDE].decode("utf-8")
    response = put(world, package_id, stored)
    assert response.status_code == 200
    assert response.json()["version"]["number"] == 1
    assert response.json()["changed"] is False
    assert count(world.db, "studio.package_version") == 1


@needs_database
def test_a_stale_base_is_a_409_and_adds_nothing(world: World) -> None:
    package_id = create(world)
    assert put(world, package_id).status_code == 200
    stale = put(world, package_id, "# Someone else wrote this\n", base=1)
    assert stale.status_code == 409
    assert stale.json()["error"] == "version_conflict"
    assert count(world.db, "studio.package_version") == 2
    assert count(world.db, "shared.audit_log") == 2
    assert len(world.stored_zips()) == 2
    assert current_files(world, package_id)[GUIDE] == TEXT.encode("utf-8")


@needs_database
def test_a_base_that_does_not_exist_yet_is_a_409(world: World) -> None:
    package_id = create(world)
    response = put(world, package_id, base=9)
    assert response.status_code == 409
    assert count(world.db, "studio.package_version") == 1


@needs_database
def test_an_audit_entry_that_cannot_be_written_stores_nothing(world: World) -> None:
    package_id = create(world)
    response = put(world, package_id, who="long-sub")
    assert response.status_code == 503
    assert response.json()["error"] == "audit_failed"
    assert count(world.db, "studio.package_version") == 1
    assert count(world.db, "shared.audit_log") == 1
    assert (
        len(world.stored_zips()) == 1
    )  # the file made before the transaction is removed
    assert current_files(world, package_id)[GUIDE] != TEXT.encode("utf-8")


@needs_database
def test_of_two_saves_from_the_same_version_exactly_one_wins(world: World) -> None:
    package_id = create(world)
    results: list[int] = []
    gate = threading.Barrier(2)

    def save(text: str) -> None:
        client = TestClient(world.client.app, raise_server_exceptions=False)
        gate.wait()
        results.append(put(world, package_id, text, base=1, client=client).status_code)

    threads = [
        threading.Thread(target=save, args=(f"# Writer {number}\n",))
        for number in (1, 2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert sorted(results) == [200, 409]
    assert count(world.db, "studio.package_version") == 2
    assert count(world.db, "shared.audit_log") == 2
    assert len(world.stored_zips()) == 2


@needs_database
def test_a_package_of_another_course_cannot_be_saved(world: World, course: Any) -> None:
    package_id = create(world)
    other = UUID(str(course(world.db, 77)))
    world.db.execute(
        "UPDATE studio.package SET course_link_id = %s WHERE id = %s",
        (other, package_id),
    )
    response = put(world, package_id)
    assert response.status_code == 403
    assert count(world.db, "studio.package_version") == 1


# --- the database account (README): the grants of the create flow are enough to save ---------------


@needs_database
def test_the_save_works_with_only_the_documented_grants(
    db: Any,
    course: Any,
    tmp_path: Path,
    log_stream: Any,  # noqa: F811
) -> None:
    course(db, 42)
    archive = tmp_path / "src.zip"
    export_zip(folder(tmp_path, "src"), archive)
    with Account(db, documented_grants()) as account:
        settings = Settings.from_env(
            {
                "STUDIO_DATABASE_URL": account.url,
                "STUDIO_STORAGE_ROOT": str(tmp_path / "store"),
                "GATEWAY_BASE_URL": BASE_URL,
            }
        )
        client = TestClient(
            create_app(settings, sessions=Sessions()), raise_server_exceptions=False
        )
        client.cookies.set(SESSION_COOKIE, "mentor-a")
        created = client.post(
            "/api/packages?slug=build-ai", content=archive.read_bytes(), headers=HEADERS
        )
        saved = client.put(
            f"/api/packages/{created.json()['id']}/activities/wk-01-guide?base=1",
            content=TEXT.encode("utf-8"),
            headers=HEADERS,
        )
    assert [created.status_code, saved.status_code] == [201, 200]
    assert count(db, "studio.package_version") == 2
    assert count(db, "shared.audit_log") == 2


# --- the hook of the store: what the route uses -------------------------------------------------


@needs_database
def test_the_hook_of_a_save_runs_inside_the_transaction_and_only_for_a_new_version(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    author = Author(iss=ISS, sub="u")
    package = create_package(db, store, link, "hooked", folder(tmp_path), author)
    seen: list[tuple[UUID, int, int]] = []

    def hook(connection: Any, package_id: UUID, number: int) -> None:
        row = connection.execute(
            "SELECT count(*) FROM studio.package_version"
        ).fetchone()
        seen.append((package_id, number, int(row[0])))  # the new row is visible here

    changed = folder(tmp_path, "changed", "a new line")
    save_version(
        db, store, link, package.id, changed, author, base_number=1, before_commit=hook
    )
    assert seen == [(package.id, 2, 2)]
    # The same content again is not a new version, so the hook does not run.
    save_version(
        db, store, link, package.id, changed, author, base_number=2, before_commit=hook
    )
    assert len(seen) == 1


@needs_database
def test_a_hook_that_refuses_rolls_the_save_back_and_removes_the_file(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    author = Author(iss=ISS, sub="u")
    package = create_package(db, store, link, "hooked", folder(tmp_path), author)

    def refuse(connection: Any, package_id: UUID, number: int) -> None:
        raise PackageStoreError("audit_failed", messages.STORE_AUDIT_FAILED)

    with pytest.raises(PackageStoreError) as caught:
        save_version(
            db,
            store,
            link,
            package.id,
            folder(tmp_path, "changed", "a new line"),
            author,
            base_number=1,
            before_commit=refuse,
        )
    assert caught.value.code == "audit_failed"
    row = db.execute("SELECT count(*) FROM studio.package_version").fetchone()
    assert row is not None and row[0] == 1
    assert len(list((tmp_path / "store").rglob("*.zip"))) == 1


@needs_database
def test_a_database_error_after_the_file_is_stored_removes_the_file(
    db: Any, course: Any, tmp_path: Path
) -> None:
    """Review of #462: the file is written first, so a database error inside the transaction must not leave it."""
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    author = Author(iss=ISS, sub="u")
    package = create_package(db, store, link, "broken", folder(tmp_path), author)

    def broken(connection: Any, package_id: UUID, number: int) -> None:
        connection.execute("SELECT * FROM studio.no_such_table")

    with pytest.raises(PackageStoreError) as caught:
        save_version(
            db,
            store,
            link,
            package.id,
            folder(tmp_path, "changed", "a new line"),
            author,
            base_number=1,
            before_commit=broken,
        )
    assert caught.value.code == "database_unavailable"
    row = db.execute("SELECT count(*) FROM studio.package_version").fetchone()
    assert row is not None and row[0] == 1  # the transaction rolled back
    assert (
        len(list((tmp_path / "store").rglob("*.zip"))) == 1
    )  # only version 1's file is left


@needs_database
def test_an_error_while_committing_keeps_the_file_the_new_version_may_need(
    db: Any, course: Any, tmp_path: Path
) -> None:
    """If COMMIT itself fails the version may exist, and deleting its file would make it unreadable.

    An orphan file is harmless and a committed version without its file is not, so the file stays."""
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    author = Author(iss=ISS, sub="u")
    package = create_package(db, store, link, "lost", folder(tmp_path), author)

    with pytest.raises(PackageStoreError) as caught:
        save_version(
            CommitLost(db),  # type: ignore[arg-type]
            store,
            link,
            package.id,
            folder(tmp_path, "changed", "a new line"),
            author,
            base_number=1,
        )
    assert caught.value.code == "database_unavailable"
    row = db.execute("SELECT count(*) FROM studio.package_version").fetchone()
    assert row is not None and row[0] == 2  # it did commit
    assert (
        len(list((tmp_path / "store").rglob("*.zip"))) == 2
    )  # and its file is still there

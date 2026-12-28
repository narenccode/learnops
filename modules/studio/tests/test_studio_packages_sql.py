"""FR-S-02, FR-S-10, SEC-02: the package routes against real PostgreSQL and a real storage folder.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see
test_studio_migration.py); without it they are skipped and show nothing about the SQL. The service is
built from its settings, as in production: `STUDIO_DATABASE_URL`, `STUDIO_STORAGE_ROOT`, the real
course-link lookup and the real package source. Only the gateway's session is a fake.
"""

from __future__ import annotations

import hashlib
import io
import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from media_storage.local import LocalStore

from studio import messages
from studio.auth import SESSION_COOKIE, AccessRefused, Principal
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Author, create_package, save_version
from studio.web import create_app
from test_package_store import folder
from test_studio_migration import ISS, URL, needs_database

AUTHOR = Author(iss=ISS, sub="mentor-1")


def principal(role: str, context_id: str) -> Principal:
    return Principal(
        iss=ISS, sub="user-7", role=role, context_id=context_id, context_title=None
    )


PRINCIPALS = {
    "mentor-a": principal("mentor", "42"),
    "mentor-b": principal("mentor", "43"),
    "admin": principal("administrator", "43"),
}


class FakeSessions:
    def session(self, cookie: str) -> Principal:
        if cookie not in PRINCIPALS:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        return PRINCIPALS[cookie]


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


class World:
    """Two courses (42 and 43), one storage folder, and the service reading both."""

    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.root = tmp_path / "store"
        self.store = LocalStore(self.root)
        self.tmp_path = tmp_path
        self.link_a = course(db, 42)
        self.link_b = course(db, 43)
        settings = Settings.from_env(
            {"STUDIO_DATABASE_URL": URL, "STUDIO_STORAGE_ROOT": str(self.root)}
        )
        self.client = TestClient(
            create_app(settings, sessions=FakeSessions()), raise_server_exceptions=False
        )

    def add(self, link: Any, slug: str, name: str = "pkg") -> Any:
        return create_package(
            self.db,
            self.store,
            link,
            slug,
            folder(self.tmp_path, f"{slug}-{name}"),
            AUTHOR,
        )

    def get(self, who: str, path: str) -> Any:
        self.client.cookies.set(SESSION_COOKIE, who)
        return self.client.get(path)


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path, log_stream: io.StringIO) -> World:
    return World(db, course, tmp_path)


def count(db: Any, table: str) -> int:
    row = db.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 - a fixed name
    assert row is not None
    return int(row[0])


@needs_database
def test_a_mentor_lists_opens_and_downloads_the_package_of_their_course(
    world: World,
) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    assert package.current is not None

    listed = world.get("mentor-a", "/api/packages")
    assert listed.status_code == 200
    (row,) = listed.json()["packages"]
    assert row["id"] == str(package.id)
    assert row["slug"] == "build-ai-assistant"
    assert row["current"]["number"] == 1
    assert row["current"]["content_hash"] == package.current.content_hash

    opened = world.get("mentor-a", f"/api/packages/{package.id}")
    assert opened.status_code == 200
    assert opened.json() == row

    exported = world.get("mentor-a", f"/api/packages/{package.id}/export")
    assert exported.status_code == 200
    assert hashlib.sha256(exported.content).hexdigest() == package.current.content_hash
    assert exported.headers["Content-Disposition"] == (
        'attachment; filename="build-ai-assistant-v1.zip"'
    )


@needs_database
def test_the_list_holds_only_the_launch_course_and_is_sorted_by_name(
    world: World,
) -> None:
    world.add(world.link_a, "zeta-pack")
    world.add(world.link_a, "alpha-pack")
    world.add(world.link_b, "other-course")

    a = world.get("mentor-a", "/api/packages").json()["packages"]
    assert [p["slug"] for p in a] == ["alpha-pack", "zeta-pack"]
    b = world.get("mentor-b", "/api/packages").json()["packages"]
    assert [p["slug"] for p in b] == ["other-course"]


@needs_database
def test_a_mentor_of_another_course_cannot_open_or_download_the_package(
    world: World,
) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    for path in (f"/api/packages/{package.id}", f"/api/packages/{package.id}/export"):
        response = world.get("mentor-b", path)
        assert response.status_code == 403
        assert response.json() == {
            "error": "other_course",
            "message": messages.OTHER_COURSE,
        }
        assert b"PK" not in response.content[:2]


@needs_database
def test_an_administrator_opens_and_downloads_a_package_of_any_course(
    world: World,
) -> None:
    package = world.add(
        world.link_a, "build-ai-assistant"
    )  # the admin launched from 43
    assert world.get("admin", f"/api/packages/{package.id}").status_code == 200
    exported = world.get("admin", f"/api/packages/{package.id}/export")
    assert exported.status_code == 200
    assert exported.content[:2] == b"PK"


@needs_database
def test_a_package_that_was_never_stored_is_a_404(world: World) -> None:
    response = world.get(
        "mentor-a", "/api/packages/00000000-0000-4000-8000-0000000000ff"
    )
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


@needs_database
def test_after_a_second_save_the_current_version_is_the_one_shown_and_sent(
    world: World,
) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    second = save_version(
        world.db,
        world.store,
        world.link_a,
        package.id,
        folder(world.tmp_path, "second", change="a second version"),
        AUTHOR,
        base_number=1,
    )
    assert second.number == 2  # `save_version` returns the new version

    row = world.get("mentor-a", f"/api/packages/{package.id}").json()
    assert row["current"]["number"] == 2
    exported = world.get("mentor-a", f"/api/packages/{package.id}/export")
    assert exported.headers["Content-Disposition"].endswith('-v2.zip"')
    assert hashlib.sha256(exported.content).hexdigest() == second.content_hash


@needs_database
def test_a_stored_zip_that_was_changed_on_disk_is_never_sent(world: World) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    (stored,) = list(world.root.rglob("*.zip"))
    stored.write_bytes(b"PK this is not what was saved")

    response = world.get("mentor-a", f"/api/packages/{package.id}/export")
    assert response.status_code == 500
    assert response.json()["message"] == messages.STORE_CONTENT_CHANGED
    assert b"not what was saved" not in response.content


@needs_database
def test_a_missing_stored_zip_is_a_503_that_says_to_try_again(world: World) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    (stored,) = list(world.root.rglob("*.zip"))
    stored.unlink()

    response = world.get("mentor-a", f"/api/packages/{package.id}/export")
    assert response.status_code == 503
    assert response.json()["message"] == messages.PACKAGES_STORAGE_READ_FAILED


@needs_database
def test_reading_changes_no_row(world: World) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    tables = ("studio.package", "studio.package_version", "shared.course_link")
    before = [count(world.db, table) for table in tables]
    for path in (
        "/api/packages",
        f"/api/packages/{package.id}",
        f"/api/packages/{package.id}/export",
    ):
        assert world.get("mentor-a", path).status_code == 200
    assert [count(world.db, table) for table in tables] == before


@needs_database
def test_the_temporary_copy_of_a_download_is_gone_afterwards(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = world.add(world.link_a, "build-ai-assistant")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(
        tempfile, "tempdir", str(scratch)
    )  # where mkdtemp puts a download
    assert (
        world.get("mentor-a", f"/api/packages/{package.id}/export").status_code == 200
    )
    assert list(scratch.iterdir()) == []

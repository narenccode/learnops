"""FR-S-06, FR-S-09, FR-S-10, OPS-06: requesting and reading builds against PostgreSQL 16 (design section 6).

A request adds one `queued` row of `studio.build` for the package's current version, and writes its audit
entry (`build.request`) in the same transaction. A second request for the same version and mode while one is
queued or running returns that build, also when two requests arrive together. The reads join the build to
its version and package, so a route can tell which course it belongs to.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py);
without it they are skipped and show nothing about the SQL. Test data only.
"""

from __future__ import annotations

import hashlib
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest
from media_storage.local import LocalStore
from psycopg.types.json import Jsonb
from test_package_store import B82
from test_studio_migration import ISS, URL, needs_database, one, package, version

from studio import messages
from studio.build_store import (
    HISTORY_MAX_PAGE,
    Build,
    find_build,
    list_builds,
    read_build_file,
    request_build,
)
from studio.db import PostgresPackages
from studio.package_store import Author, PackageStoreError, create_package

AUTHOR = Author(iss=ISS, sub="user-7")
MBZ = b"pretend this is a Moodle backup file"


def connect() -> Any:
    return psycopg.connect(URL, autocommit=True)


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.store = LocalStore(tmp_path / "store")
        self.link = course(db, 42)
        made = create_package(db, self.store, self.link, "pkg", B82, AUTHOR)
        assert made.current is not None
        self.package = made
        self.version_id = made.current.id
        self.packages = PostgresPackages(connect, self.store, connect)

    def ask(self, mode: str = "full", author: Author = AUTHOR) -> tuple[Build, bool]:
        return self.packages.request_build(self.package, mode, author, context_id="42")

    def rows(self) -> int:
        return int(one(self.db, "SELECT count(*) FROM studio.build"))

    def finish(self, build_id: UUID, state: str) -> None:
        """Move a build to a finished state the way the worker would (a generated one has its file)."""
        if state == "generated":
            self.db.execute(
                "UPDATE studio.build SET state = 'generated', mbz_path = %s, mbz_sha256 = %s WHERE id = %s",
                (f"builds/{build_id}/aaaaaaaaaaaaaaaa.mbz", "a" * 64, build_id),
            )
        else:
            self.db.execute(
                "UPDATE studio.build SET state = 'failed' WHERE id = %s", (build_id,)
            )

    def generated(self, data: bytes = MBZ, **change: Any) -> Build:
        """A generated build whose file is in the store; `change` sets other columns of the row."""
        made, _ = self.ask()
        digest = hashlib.sha256(data).hexdigest()
        key = f"builds/{made.id}/{digest[:16]}.mbz"
        source = self.tmp_path / "source.mbz"
        source.write_bytes(data)
        self.store.put_file(key, source)
        values: dict[str, Any] = {
            "state": "generated",
            "mbz_path": key,
            "mbz_sha256": digest,
            "result": Jsonb({"size_bytes": len(data)}),
            **change,
        }
        names = ", ".join(f"{name} = %s" for name in values)
        self.db.execute(
            f"UPDATE studio.build SET {names} WHERE id = %s",  # noqa: S608 - fixed names
            (*values.values(), made.id),
        )
        found = find_build(self.db, made.id)
        assert found is not None
        return found


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


@needs_database
def test_a_request_adds_one_queued_build_for_the_current_version(world: World) -> None:
    found, created = world.ask()
    assert created is True
    assert (found.state, found.restore_state, found.mode) == (
        "queued",
        "pending",
        "full",
    )
    assert found.version_number == 1
    assert found.package_id == world.package.id
    assert found.course_link_id == world.link
    row = world.db.execute(
        "SELECT package_version_id, requested_by_iss, requested_by_sub FROM studio.build"
    ).fetchall()
    assert row == [(world.version_id, ISS, "user-7")]


@needs_database
def test_a_second_request_for_a_queued_or_running_build_returns_it(
    world: World,
) -> None:
    first, _ = world.ask()
    again, created = world.ask()
    assert (again.id, created) == (first.id, False)
    world.db.execute(
        "UPDATE studio.build SET state = 'running', claimed_by = 'worker-a', "
        "lease_expires_at = now() + interval '1 minute' WHERE id = %s",
        (first.id,),
    )
    while_running, created = world.ask()
    assert (while_running.id, created) == (first.id, False)
    assert world.rows() == 1


@needs_database
@pytest.mark.parametrize("state", ["generated", "failed"])
def test_a_finished_build_does_not_stop_a_new_request(world: World, state: str) -> None:
    first, _ = world.ask()
    world.finish(first.id, state)
    second, created = world.ask()
    assert created is True and second.id != first.id and second.state == "queued"
    assert world.rows() == 2


@needs_database
def test_another_mode_or_another_version_is_another_build(world: World) -> None:
    first, _ = world.ask("full")
    other_mode, created_mode = world.ask("sections-only")
    assert created_mode is True and other_mode.id != first.id
    second_version = version(
        world.db,
        world.package.id,
        version_no=2,
        storage_path="packages/p/v2-bbbb.zip",
        content_hash="b" * 64,
    )
    built, _ = request_build(world.db, second_version, "full", AUTHOR)
    assert built != first.id
    assert world.rows() == 3


@needs_database
def test_requests_that_arrive_together_make_one_build(world: World) -> None:
    results: list[tuple[Build, bool]] = []
    errors: list[BaseException] = []
    barrier = threading.Barrier(6)

    def go() -> None:
        try:
            barrier.wait()
            results.append(world.ask())
        except BaseException as error:  # noqa: BLE001 - reported by the assertion below
            errors.append(error)

    threads = [threading.Thread(target=go) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert sorted(created for _, created in results) == [False] * 5 + [True]
    assert len({found.id for found, _ in results}) == 1
    assert world.rows() == 1
    assert (
        one(
            world.db,
            "SELECT count(*) FROM shared.audit_log WHERE action = 'build.request'",
        )
        == 1
    )


@needs_database
def test_the_audit_entry_is_written_with_the_build(world: World) -> None:
    found, _ = world.ask()
    rows = world.db.execute(
        "SELECT module, actor, action, iss, lti_context_id, object_ids FROM shared.audit_log "
        "WHERE action = 'build.request'"
    ).fetchall()
    assert rows == [
        (
            "studio",
            "user-7",
            "build.request",
            ISS,
            "42",
            {
                "package_id": str(world.package.id),
                "version": 1,
                "build_id": str(found.id),
                "mode": "full",
            },
        )
    ]


@needs_database
def test_a_repeat_request_writes_no_second_entry(world: World) -> None:
    world.ask()
    world.ask()
    assert (
        one(
            world.db,
            "SELECT count(*) FROM shared.audit_log WHERE action = 'build.request'",
        )
        == 1
    )


@needs_database
def test_an_audit_entry_that_cannot_be_written_adds_no_build(world: World) -> None:
    too_long = Author(iss=ISS, sub="s" * 300)  # longer than an audit entry allows
    with pytest.raises(PackageStoreError) as caught:
        world.ask(author=too_long)
    assert caught.value.code == "audit_failed"
    assert world.rows() == 0


@needs_database
def test_a_build_is_read_with_its_version_course_and_reasons(world: World) -> None:
    made, _ = world.ask()
    world.db.execute(
        "UPDATE studio.build SET state = 'failed', result = %s, finished_at = now() WHERE id = %s",
        (Jsonb({"messages": ["A sentence for the mentor."]}), made.id),
    )
    found = find_build(world.db, made.id)
    assert found is not None
    assert found.state == "failed"
    assert found.reasons == ("A sentence for the mentor.",)
    assert found.finished_at is not None
    assert found.mbz_path is None and found.size_bytes is None
    assert world.package.current is not None
    assert found.content_hash == world.package.current.content_hash


@needs_database
def test_a_generated_build_is_read_with_its_file_and_restore_result(
    world: World,
) -> None:
    made = world.generated(
        restore_state="failed",
        restore_result=Jsonb(
            {"outcome": "failed", "message": "Moodle refused the file."}
        ),
    )
    assert made.state == "generated" and made.restore_state == "failed"
    assert made.restore_message == "Moodle refused the file."
    assert made.size_bytes == len(MBZ)
    assert made.mbz_sha256 == hashlib.sha256(MBZ).hexdigest()
    assert made.mbz_path is not None and made.mbz_path.startswith("builds/")


@needs_database
def test_an_unknown_build_is_none(world: World) -> None:
    assert find_build(world.db, UUID("00000000-0000-4000-8000-0000000000ff")) is None


@needs_database
def test_the_builds_of_a_package_are_listed_newest_first_and_only_its_own(
    world: World, course: Any
) -> None:
    first, _ = world.ask()
    world.finish(first.id, "failed")
    second, _ = world.ask()
    other_link = course(world.db, 43)
    other_package = package(world.db, other_link, "elsewhere")
    other_version = version(world.db, other_package)
    request_build(world.db, other_version, "full", AUTHOR)
    listed = list_builds(world.db, world.package.id)
    assert [item.id for item in listed.builds] == [second.id, first.id]
    assert listed.next_before is None
    unknown = list_builds(world.db, UUID("00000000-0000-4000-8000-0000000000ff"))
    assert unknown.builds == [] and unknown.next_before is None


def make_history(world: World, count: int) -> list[UUID]:
    """`count` finished builds of the package, oldest first."""
    made: list[UUID] = []
    for _ in range(count):
        build, _ = world.ask()
        world.finish(build.id, "failed")
        made.append(build.id)
    return made


def read_all(world: World, limit: int) -> tuple[list[UUID], int]:
    """Every build of the package read `limit` at a time: the ids in the order read, and the pages taken."""
    seen: list[UUID] = []
    pages = 0
    cursor: UUID | None = None
    while True:
        page = list_builds(world.db, world.package.id, before=cursor, limit=limit)
        seen += [item.id for item in page.builds]
        pages += 1
        if page.next_before is None:
            return seen, pages
        cursor = page.next_before


@needs_database
def test_the_history_is_read_a_page_at_a_time_and_every_build_is_reached(
    world: World,
) -> None:
    """FR-S-09 "any previous version": no build is out of reach, however many there are (review of #471)."""
    made = make_history(world, 5)
    seen, pages = read_all(world, 2)
    assert seen == list(reversed(made))
    assert pages == 3


@needs_database
def test_a_history_that_fills_its_last_page_exactly_has_no_empty_page_after_it(
    world: World,
) -> None:
    made = make_history(world, 4)
    seen, pages = read_all(world, 2)
    assert seen == list(reversed(made))
    assert pages == 2


@needs_database
def test_builds_made_in_the_same_instant_are_each_reached_once(world: World) -> None:
    """The cursor is the build's time and id together: equal times must not skip or repeat a build."""
    made = make_history(world, 4)
    world.db.execute(
        "UPDATE studio.build SET created_at = %s",
        (datetime(2026, 12, 18, 9, 0, tzinfo=UTC),),
    )
    seen, _ = read_all(world, 1)
    assert sorted(seen, key=str) == sorted(made, key=str)
    assert len(set(seen)) == 4
    assert seen == sorted(
        made, key=str, reverse=True
    )  # the id breaks the tie, newest id first


@needs_database
def test_a_cursor_that_is_not_a_build_of_this_package_is_refused(
    world: World, course: Any
) -> None:
    make_history(world, 2)
    other_link = course(world.db, 43)
    other_package = package(world.db, other_link, "elsewhere")
    other_version = version(world.db, other_package)
    elsewhere, _ = request_build(world.db, other_version, "full", AUTHOR)
    for cursor in (elsewhere, UUID("00000000-0000-4000-8000-0000000000ff")):
        with pytest.raises(PackageStoreError) as caught:
            list_builds(world.db, world.package.id, before=cursor)
        assert caught.value.code == "bad_cursor"


@needs_database
def test_a_page_size_the_store_cannot_serve_is_a_programming_error(
    world: World,
) -> None:
    for size in (0, -1, HISTORY_MAX_PAGE + 1):
        with pytest.raises(ValueError):
            list_builds(world.db, world.package.id, limit=size)


@needs_database
def test_the_stored_file_is_copied_out_when_its_hash_matches(
    world: World, tmp_path: Path
) -> None:
    made = world.generated()
    destination = tmp_path / "out.mbz"
    read_build_file(world.store, made, destination)
    assert destination.read_bytes() == MBZ


@needs_database
def test_a_stored_file_that_changed_is_removed_and_never_handed_out(
    world: World, tmp_path: Path
) -> None:
    made = world.generated()
    assert made.mbz_path is not None
    (tmp_path / "store" / made.mbz_path).write_bytes(b"someone changed this file")
    destination = tmp_path / "out.mbz"
    with pytest.raises(PackageStoreError) as caught:
        read_build_file(world.store, made, destination)
    assert (caught.value.code, caught.value.message) == (
        "storage_failed",
        messages.BUILD_FILE_CHANGED,
    )
    assert not destination.exists()


@needs_database
def test_a_stored_file_that_is_missing_is_a_storage_failure(
    world: World, tmp_path: Path
) -> None:
    made = world.generated()
    assert made.mbz_path is not None
    (tmp_path / "store" / made.mbz_path).unlink()
    with pytest.raises(PackageStoreError) as caught:
        read_build_file(world.store, made, tmp_path / "out.mbz")
    assert caught.value.code == "storage_failed"
    assert caught.value.message == messages.BUILD_FILE_UNREADABLE

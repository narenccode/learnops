"""The `studio` schema migration (PRD OPS-07, §C1.5; Studio design §5).

The SQL runs only when TEST_DATABASE_URL names an empty PostgreSQL 16 database, like the tests of
`libs/db_migrate`. Without the variable those tests are skipped and show nothing about the SQL.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from db_migrate.discovery import discover
from db_migrate.postgres import open_store
from db_migrate.runner import down, pending, up
from db_migrate.tests.test_postgres import require_empty

REPO = Path(__file__).resolve().parents[3]
URL = os.environ.get("TEST_DATABASE_URL", "")
AREAS = ("shared", "studio")

needs_database = pytest.mark.skipif(
    not URL, reason="TEST_DATABASE_URL is not set: SQL not tested"
)

HASH = "a" * 64
ISS = "https://moodle.invalid"


def migrations() -> list[Any]:
    return [m for m in discover(REPO) if m.area in AREAS]


def revert(area: str) -> None:
    with open_store(URL, write=True) as store:
        while down(store, migrations(), area) is not None:
            pass


def test_the_runner_finds_the_studio_migration_after_the_shared_ones() -> None:
    labels = [f"{m.area}/{m.name}" for m in migrations()]
    assert labels[-7:] == [
        "studio/0001_packages_and_builds",
        "studio/0002_build_lease",
        "studio/0003_version_validation",
        "studio/0004_cli_build_access",
        "studio/0005_import_queue",
        "studio/0006_practice_draft",
        "studio/0007_practice_draft_queue",
    ]
    assert [m.area for m in migrations()][:-7] == ["shared"] * (len(labels) - 7)


@pytest.fixture
def empty() -> Iterator[Any]:
    """A connection to a database checked to be empty, and left empty again."""
    import psycopg

    with psycopg.connect(URL, autocommit=True) as connection:
        require_empty(
            connection
        )  # before the `try`: a refused database is never cleaned
        try:
            yield connection
        finally:
            revert("studio")
            revert("shared")
            connection.execute("DROP TABLE IF EXISTS shared.schema_migration")
            connection.execute("DROP SCHEMA IF EXISTS shared")


@pytest.fixture
def db(empty: Any) -> Any:
    with open_store(URL, write=True) as store:
        up(store, migrations())
    return empty


def one(db: Any, sql: str, *values: object) -> Any:
    row = db.execute(sql, values).fetchone()
    assert row is not None
    return row[0]


def course(db: Any, number: int = 7) -> Any:
    return one(
        db,
        "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id) "
        "VALUES (%s, %s, 'moodle53', %s) RETURNING id",
        ISS,
        str(number),
        number,
    )


def package(db: Any, link: Any, slug: str = "build-ai-assistant") -> Any:
    return one(
        db,
        "INSERT INTO studio.package (course_link_id, slug) VALUES (%s, %s) RETURNING id",
        link,
        slug,
    )


def version(db: Any, package_id: Any, **change: Any) -> Any:
    values = {
        "package_id": package_id,
        "version_no": 1,
        "content_hash": HASH,
        "storage_path": "packages/p1/1.zip",
        "author_iss": ISS,
        "author_sub": "u1",
        **change,
    }
    return one(
        db,
        f"INSERT INTO studio.package_version ({', '.join(values)}) "  # noqa: S608 - fixed names
        f"VALUES ({', '.join(['%s'] * len(values))}) RETURNING id",
        *values.values(),
    )


def build(db: Any, version_id: Any, **change: Any) -> Any:
    values = {
        "package_version_id": version_id,
        "mode": "full",
        "requested_by_iss": ISS,
        "requested_by_sub": "u1",
        **change,
    }
    return one(
        db,
        f"INSERT INTO studio.build ({', '.join(values)}) "  # noqa: S608 - fixed names
        f"VALUES ({', '.join(['%s'] * len(values))}) RETURNING id",
        *values.values(),
    )


def refused() -> Any:
    import psycopg

    return pytest.raises(psycopg.errors.IntegrityError)


@needs_database
def test_up_down_up_and_down_removes_only_the_studio_schema(empty: Any) -> None:
    schemas = "SELECT count(*) FROM pg_namespace WHERE nspname = %s"
    with open_store(URL, write=True) as store:
        up(store, migrations())
    revert("studio")
    assert one(empty, schemas, "studio") == 0
    assert one(empty, schemas, "shared") == 1
    assert one(empty, "SELECT count(*) FROM shared.course_link") == 0
    with open_store(URL, write=True) as store:
        assert [m.area for m in pending(store, migrations())] == ["studio"] * 7
        up(store, migrations())
    assert one(empty, schemas, "studio") == 1


@needs_database
def test_a_package_a_version_and_a_build_can_be_stored(db: Any) -> None:
    package_id = package(db, course(db))
    version_id = version(db, package_id)
    db.execute(
        "UPDATE studio.package SET current_version_id = %s WHERE id = %s",
        (version_id, package_id),
    )
    build_id = build(db, version_id)
    row = db.execute(
        "SELECT state, restore_state, mbz_path FROM studio.build WHERE id = %s",
        (build_id,),
    ).fetchone()
    assert row == ("queued", "pending", None)


@needs_database
def test_a_slug_is_used_once_per_course(db: Any) -> None:
    link = course(db)
    package(db, link)
    package(db, course(db, 8))  # the same slug in another course is allowed
    with refused():
        package(db, link)


@needs_database
@pytest.mark.parametrize("slug", ["", "Upper", "two--hyphens", "-lead", "a b", "end\n"])
def test_a_slug_that_b1_forbids_is_refused(db: Any, slug: str) -> None:
    with refused():
        package(db, course(db), slug)


@needs_database
def test_a_course_link_that_has_a_package_cannot_be_deleted(db: Any) -> None:
    link = course(db)
    package(db, link)
    with refused():
        db.execute("DELETE FROM shared.course_link WHERE id = %s", (link,))


@needs_database
def test_the_current_version_belongs_to_its_package(db: Any) -> None:
    link = course(db)
    first, second = package(db, link), package(db, link, "other")
    other_version = version(db, second)
    with refused():
        db.execute(
            "UPDATE studio.package SET current_version_id = %s WHERE id = %s",
            (other_version, first),
        )


@needs_database
def test_a_version_number_is_used_once_per_package(db: Any) -> None:
    package_id = package(db, course(db))
    version(db, package_id)
    version(db, package_id, version_no=2)
    with refused():
        version(db, package_id)


@needs_database
@pytest.mark.parametrize(
    "change",
    [
        {"version_no": 0},
        {"content_hash": "A" * 64},
        {"content_hash": "a" * 63},
        {"author_iss": ""},
        {"author_sub": ""},
    ],
)
def test_a_version_with_a_wrong_value_is_refused(
    db: Any, change: dict[str, Any]
) -> None:
    with refused():
        version(db, package(db, course(db)), **change)


BAD_PATHS = [
    "",
    "/abs/file",
    "https://example.invalid/file",
    "C:/file",
    "a\\b",
    "../file",
    "a/../file",
    "a/./file",
    "a//file",
    "a/",
]


@needs_database
@pytest.mark.parametrize("path", BAD_PATHS)
def test_a_storage_path_is_relative(db: Any, path: str) -> None:
    with refused():
        version(db, package(db, course(db)), storage_path=path)


@needs_database
@pytest.mark.parametrize("path", BAD_PATHS)
def test_an_mbz_path_is_relative(db: Any, path: str) -> None:
    version_id = version(db, package(db, course(db)))
    with refused():
        build(db, version_id, state="generated", mbz_path=path)


@needs_database
@pytest.mark.parametrize(
    "change",
    [
        {"mode": "partial"},
        {"state": "done"},
        {"restore_state": "unknown"},
        {"state": "generated"},  # a generated build has its file
        {"requested_by_iss": ""},
        {"requested_by_sub": ""},
    ],
)
def test_a_build_with_a_wrong_value_is_refused(db: Any, change: dict[str, Any]) -> None:
    version_id = version(db, package(db, course(db)))
    with refused():
        build(db, version_id, **change)


@needs_database
def test_a_generated_build_with_its_file_is_stored(db: Any) -> None:
    version_id = version(db, package(db, course(db)))
    for mode in ("full", "sections-only"):
        build(
            db,
            version_id,
            mode=mode,
            state="generated",
            mbz_path="builds/1.mbz",
            mbz_sha256=HASH,
        )


def _after(minutes: int) -> Any:
    import datetime

    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(
        minutes=minutes
    )


@needs_database
def test_a_running_build_has_a_worker_and_a_lease(db: Any) -> None:
    version_id = version(db, package(db, course(db)))
    with refused():
        build(db, version_id, state="running")
    with refused():
        build(db, version_id, state="running", claimed_by="worker-a")
    with refused():
        build(db, version_id, state="running", lease_expires_at=_after(1))
    build(
        db,
        version_id,
        state="running",
        claimed_by="worker-a",
        lease_expires_at=_after(1),
    )


@needs_database
def test_a_generated_build_has_the_hash_of_its_file(db: Any) -> None:
    version_id = version(db, package(db, course(db)))
    with refused():
        build(db, version_id, state="generated", mbz_path="builds/1.mbz")
    with refused():
        build(
            db,
            version_id,
            state="generated",
            mbz_path="builds/1.mbz",
            mbz_sha256="not a hash",
        )


@needs_database
def test_a_build_starts_unclaimed_with_no_attempts(db: Any) -> None:
    build_id = build(db, version(db, package(db, course(db))))
    row = db.execute(
        "SELECT claimed_by, lease_expires_at, heartbeat_at, attempts, mbz_sha256 "
        "FROM studio.build WHERE id = %s",
        (build_id,),
    ).fetchone()
    assert row == (None, None, None, 0, None)


@needs_database
def test_the_lease_migration_goes_down_and_up_and_keeps_the_builds(db: Any) -> None:
    build_id = build(db, version(db, package(db, course(db))))
    columns = (
        "SELECT count(*) FROM information_schema.columns "
        "WHERE table_schema = 'studio' AND table_name = 'build' AND column_name = ANY(%s)"
    )
    added = ["claimed_by", "lease_expires_at", "heartbeat_at", "attempts", "mbz_sha256"]
    assert one(db, columns, added) == 5
    with open_store(URL, write=True) as store:
        down(store, migrations(), "studio")  # 0007
        down(store, migrations(), "studio")  # 0006
        down(store, migrations(), "studio")  # 0005
        down(store, migrations(), "studio")  # 0004
        down(store, migrations(), "studio")  # 0003
        reverted = down(store, migrations(), "studio")
        assert reverted is not None and reverted.name == "0002_build_lease"
    assert one(db, columns, added) == 0
    assert one(db, "SELECT count(*) FROM studio.build WHERE id = %s", build_id) == 1
    with open_store(URL, write=True) as store:
        assert [m.name for m in pending(store, migrations())] == [
            "0002_build_lease",
            "0003_version_validation",
            "0004_cli_build_access",
            "0005_import_queue",
            "0006_practice_draft",
            "0007_practice_draft_queue",
        ]
        up(store, migrations())
    assert one(db, columns, added) == 5


@needs_database
def test_a_rollback_with_generated_and_running_builds_can_go_up_again(db: Any) -> None:
    """Review of #458: `down` keeps the rows but drops the hash and lease columns, so the builds a release
    had generated or was running have neither when `up` runs again. The two constraints are added NOT VALID
    so that rolling back and forward again works and no row is edited by hand; rows written after it are
    still checked."""
    version_id = version(db, package(db, course(db)))
    generated = build(
        db, version_id, state="generated", mbz_path="builds/1.mbz", mbz_sha256=HASH
    )
    running = build(
        db,
        version_id,
        state="running",
        claimed_by="worker-a",
        lease_expires_at=_after(1),
    )
    with open_store(URL, write=True) as store:
        down(store, migrations(), "studio")  # 0007
        down(store, migrations(), "studio")  # 0006
        down(store, migrations(), "studio")  # 0005
        down(store, migrations(), "studio")  # 0004
        down(store, migrations(), "studio")  # 0003
        assert down(store, migrations(), "studio") is not None
    with open_store(URL, write=True) as store:
        up(
            store, migrations()
        )  # stopped with CheckViolation before the constraints were NOT VALID
    assert one(db, "SELECT count(*) FROM studio.build") == 2
    states = {
        row[0]: row[1]
        for row in db.execute("SELECT id, state FROM studio.build").fetchall()
    }
    assert states == {generated: "generated", running: "running"}
    # What was written after the rollback is checked as before.
    with refused():
        build(db, version_id, state="generated", mbz_path="builds/2.mbz")
    with refused():
        build(db, version_id, state="running")
    # An old row that lost its hash cannot be changed until it has one again: the check runs on every update.
    with refused():
        db.execute(
            "UPDATE studio.build SET restore_state = 'failed' WHERE id = %s",
            (generated,),
        )


@needs_database
def test_after_a_rollback_an_old_running_row_is_failed_by_hand_and_a_generated_one_needs_its_hash(
    db: Any,
) -> None:
    """The README's Undo says what an administrator does with the rows a rollback left (review of #458):
    a running row has no lease any more, so no worker takes it, and it is set to `failed`; a generated row
    cannot be changed until its hash is back, and one update that sets the hash and the change passes."""
    from studio import builds

    version_id = version(db, package(db, course(db)))
    generated = build(
        db, version_id, state="generated", mbz_path="builds/1.mbz", mbz_sha256=HASH
    )
    running = build(
        db,
        version_id,
        state="running",
        claimed_by="worker-a",
        lease_expires_at=_after(-5),  # a lease that had run out before the rollback
    )
    with open_store(URL, write=True) as store:
        down(store, migrations(), "studio")  # 0007
        down(store, migrations(), "studio")  # 0006
        down(store, migrations(), "studio")  # 0005
        down(store, migrations(), "studio")  # 0004
        down(store, migrations(), "studio")  # 0003
        assert down(store, migrations(), "studio") is not None
    with open_store(URL, write=True) as store:
        up(store, migrations())
    # No worker takes the running row again: a missing lease is not an expired one.
    assert builds.claim_next(db, "worker-b", lease_seconds=60) is None
    # It cannot be changed and stay `running`, but it can be set to `failed`.
    with refused():
        db.execute(
            "UPDATE studio.build SET restore_state = 'failed' WHERE id = %s", (running,)
        )
    db.execute("UPDATE studio.build SET state = 'failed' WHERE id = %s", (running,))
    assert one(db, "SELECT state FROM studio.build WHERE id = %s", running) == "failed"
    # The generated row: a change without its hash is refused, a change that brings the hash back passes.
    with refused():
        db.execute(
            "UPDATE studio.build SET restore_state = 'failed' WHERE id = %s",
            (generated,),
        )
    db.execute(
        "UPDATE studio.build SET restore_state = 'failed', mbz_sha256 = %s WHERE id = %s",
        (HASH, generated),
    )
    assert (
        one(db, "SELECT restore_state FROM studio.build WHERE id = %s", generated)
        == "failed"
    )

"""FR-S-06, FR-S-09: a worker takes a queued build, builds the `.mbz` and stores it.

The service runs as in production: a real PostgreSQL schema and a real storage folder; only the clock is
fixed. These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see
test_studio_migration.py); without it they are skipped and show nothing about the SQL.

That a generated file restores on Moodle 5.3 is proved only by the harness (module rule 1, design item
40), never here: every build in these tests stays `restore_state = pending`.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import logging
import tarfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from media_storage.local import LocalStore

from studio import builds
from studio.backup import build_mbz
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Author, create_package
from studio.package_zip import export_zip
from test_package_store import B82, folder
from test_studio_migration import ISS, build, needs_database, one, package, version

NOW = 1_797_055_097
AUTHOR = Author(iss=ISS, sub="mentor-1")
SETTINGS = Settings.from_env({})


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.store = LocalStore(tmp_path / "store")
        self.link = course(db, 42)
        self.count = 0

    def stored(self, source: Path) -> Any:
        """The id of a stored version made from the package folder `source`."""
        self.count += 1
        made = create_package(
            self.db, self.store, self.link, f"pkg-{self.count}", source, AUTHOR
        )
        assert made.current is not None
        return made.current.id

    def queue(self, version_id: Any, mode: str = "full") -> Any:
        return build(self.db, version_id, mode=mode)

    def run(self, worker: str = "worker-a", settings: Settings = SETTINGS) -> bool:
        return builds.process_one(
            self.db, self.store, settings, worker_id=worker, now=lambda: NOW
        )

    def state(self, build_id: Any) -> Any:
        found = self.db.execute(
            "SELECT state, mbz_path, mbz_sha256, result, restore_state, claimed_by "
            "FROM studio.build WHERE id = %s",
            (build_id,),
        ).fetchone()
        assert found is not None
        return found

    def files(self) -> list[str]:
        return self.store.list_keys("builds")


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


@needs_database
def test_an_empty_queue_is_not_work(world: World) -> None:
    assert world.run() is False


@needs_database
def test_a_queued_build_becomes_a_stored_mbz_that_waits_for_the_restore_test(
    world: World,
) -> None:
    build_id = world.queue(world.stored(B82))
    assert world.run() is True
    state, path, digest, result, restore, _ = world.state(build_id)
    assert state == "generated"
    assert path is not None and path.startswith(f"builds/{build_id}/")
    assert path.endswith(".mbz") and "//" not in path and not path.startswith("/")
    data = world.store.read_bytes(path, max_bytes=50_000_000)
    assert hashlib.sha256(data).hexdigest() == digest
    assert result == {"size_bytes": len(data)}
    assert restore == "pending"
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(data))) as archive:
        assert "moodle_backup.xml" in archive.getnames()


@needs_database
def test_the_file_is_built_from_the_stored_version_and_the_same_time_gives_the_same_bytes(
    world: World,
) -> None:
    build_id = world.queue(world.stored(B82))
    world.run()
    path = world.state(build_id)[1]
    assert world.store.read_bytes(path, max_bytes=50_000_000) == build_mbz(B82, now=NOW)


@needs_database
def test_the_build_is_of_the_version_that_was_asked_for_not_the_newest(
    world: World,
) -> None:
    older = folder(world.tmp_path, "older")
    newer = folder(world.tmp_path, "newer", change="A later edit.")
    first, second = world.stored(older), world.stored(newer)
    one_id, two_id = world.queue(first), world.queue(second)
    world.run()
    world.run()
    assert world.store.read_bytes(
        world.state(one_id)[1], max_bytes=50_000_000
    ) == build_mbz(older, now=NOW)
    assert world.store.read_bytes(
        world.state(two_id)[1], max_bytes=50_000_000
    ) == build_mbz(newer, now=NOW)


@needs_database
def test_a_package_the_writer_refuses_fails_the_build_with_every_reason_and_stores_nothing(
    world: World,
) -> None:
    broken = folder(world.tmp_path, "broken")
    (
        broken / "weeks" / "01-guide.md"
    ).unlink()  # the course names this page, so B1 refuses
    build_id = world.queue(world.stored(broken))
    assert world.run() is True
    state, path, digest, result, restore, _ = world.state(build_id)
    assert (state, path, digest, restore) == ("failed", None, None, "pending")
    assert all(isinstance(text, str) and text for text in result["messages"])
    assert "01-guide.md" in " ".join(
        result["messages"]
    )  # says where, so the mentor can fix it
    assert world.files() == []


@needs_database
def test_a_stored_zip_that_is_not_a_zip_fails_the_build_without_a_trace_of_its_content(
    world: World,
) -> None:
    data = b"this is not a zip"
    key = "packages/odd/v1-0000.zip"
    world.store.put_bytes(key, data)
    package_id = package(world.db, world.link, "odd")
    version_id = version(
        world.db,
        package_id,
        storage_path=key,
        content_hash=hashlib.sha256(data).hexdigest(),
    )
    build_id = world.queue(version_id)
    world.run()
    state, path, _, result, _, _ = world.state(build_id)
    assert (state, path) == ("failed", None)
    assert result["messages"]
    assert "this is not" not in str(result)
    assert world.files() == []


@needs_database
def test_a_stored_zip_that_no_longer_matches_its_hash_is_never_built(
    world: World,
) -> None:
    version_id = world.stored(B82)
    path = one(
        world.db,
        "SELECT storage_path FROM studio.package_version WHERE id = %s",
        version_id,
    )
    # Another valid package under the same key: only the hash tells it from the one that was saved.
    other = world.tmp_path / "other.zip"
    export_zip(
        folder(world.tmp_path, "other", change="Someone edited the file."), other
    )
    world.store.put_bytes(path, other.read_bytes())
    build_id = world.queue(version_id)
    world.run()
    state, mbz, _, result, _, _ = world.state(build_id)
    assert (state, mbz) == ("failed", None)
    assert result["messages"]
    assert world.files() == []


@needs_database
def test_a_stored_zip_that_is_missing_fails_the_build(world: World) -> None:
    version_id = world.stored(B82)
    path = one(
        world.db,
        "SELECT storage_path FROM studio.package_version WHERE id = %s",
        version_id,
    )
    world.store.delete(path)
    build_id = world.queue(version_id)
    world.run()
    assert world.state(build_id)[0] == "failed"
    assert world.files() == []


@needs_database
def test_a_sections_only_build_is_failed_with_a_sentence_until_that_mode_exists(
    world: World,
) -> None:
    build_id = world.queue(world.stored(B82), mode="sections-only")
    assert world.run() is True
    state, path, _, result, _, _ = world.state(build_id)
    assert (state, path) == ("failed", None)
    assert "sections-only" in " ".join(result["messages"])
    assert world.files() == []


@needs_database
def test_a_worker_that_lost_its_lease_while_building_leaves_no_file_and_no_change(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_id = world.queue(world.stored(B82))
    real = builds.build_mbz

    def slow(*args: Any, **kwargs: Any) -> bytes:
        # While worker-a builds, its lease runs out and worker-b takes the job.
        world.db.execute(
            "UPDATE studio.build SET lease_expires_at = now() - interval '1 second' WHERE id = %s",
            (build_id,),
        )
        assert builds.claim_next(world.db, "worker-b", lease_seconds=60.0) is not None
        return real(*args, **kwargs)

    monkeypatch.setattr(builds, "build_mbz", slow)
    assert world.run("worker-a") is True
    state, path, _, _, _, claimed_by = world.state(build_id)
    assert (state, path, claimed_by) == ("running", None, "worker-b")
    assert world.files() == []  # worker-a removed the file it wrote


@needs_database
def test_the_log_names_the_build_and_never_a_path_or_the_package_text(
    world: World, log_stream: io.StringIO
) -> None:
    build_id = world.queue(world.stored(B82))
    world.run()
    text = log_stream.getvalue()
    assert str(build_id) in text
    assert str(world.tmp_path) not in text
    assert "weeks" not in text


@needs_database
def test_the_time_zone_setting_decides_where_a_start_date_is_midnight(
    world: World,
) -> None:
    dated = folder(world.tmp_path, "dated")
    course_file = dated / "course.yaml"
    document = yaml.safe_load(course_file.read_text(encoding="utf-8"))
    document["sections"][0]["unlock"] = {"after": None, "start_date": "2026-12-19"}
    course_file.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    build_id = world.queue(world.stored(dated))
    kolkata = Settings.from_env({"STUDIO_BUILD_TIMEZONE": "Asia/Kolkata"})
    world.run(settings=kolkata)
    built = world.store.read_bytes(world.state(build_id)[1], max_bytes=50_000_000)
    assert built == build_mbz(dated, now=NOW, timezone="Asia/Kolkata")
    assert built != build_mbz(dated, now=NOW, timezone="UTC")

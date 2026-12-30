"""FR-S-08, OPS-10: an uploaded backup waits for the worker, and the worker makes the package.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see
test_studio_migration.py); without it they are skipped and show nothing about the SQL.
"""

from __future__ import annotations

import io
import logging
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import pytest
import yaml
from media_storage.base import StorageError
from media_storage.local import LocalStore

from studio import import_queue, messages
from studio.backup import build_mbz
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Author, PackageStoreError
from test_package_store import B82
from test_studio_migration import ISS, needs_database, one

AUTHOR = Author(iss=ISS, sub="mentor-1")
SETTINGS = Settings.from_env({})
NOW = 1_797_055_097
pytestmark = needs_database


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.store = LocalStore(tmp_path / "store")
        self.link = course(db, 42)

    def queued(self, slug: str = "from-backup", data: bytes | None = None) -> Any:
        """Queue an import of the sample course's backup, or of `data`."""
        archive = self.tmp_path / "upload.mbz"
        archive.write_bytes(build_mbz(B82, now=NOW) if data is None else data)
        return import_queue.request_import(
            self.db, self.store, self.link, slug, archive, AUTHOR, context_id="42"
        )

    def run(self, worker: str = "worker-a") -> bool:
        return import_queue.process_one(self.db, self.store, SETTINGS, worker_id=worker)

    def job(self, job_id: Any) -> Any:
        found = self.db.execute(
            "SELECT state, result, attempts, package_id, upload_path "
            "FROM studio.import_job WHERE id = %s",
            (job_id,),
        ).fetchone()
        assert found is not None
        return found

    def has_file(self, key: str) -> bool:
        return (self.tmp_path / "store" / key).is_file()

    def expire(self, job_id: Any) -> None:
        self.db.execute(
            "UPDATE studio.import_job SET lease_expires_at = now() - interval '1 second' "
            "WHERE id = %s",
            (job_id,),
        )


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


def test_an_import_waits_with_its_upload_stored(world: World) -> None:
    job_id = world.queued()
    state, result, attempts, package_id, upload = world.job(job_id)
    assert (state, result, attempts, package_id) == ("queued", None, 0, None)
    assert not upload.startswith("/") and world.has_file(upload)
    assert one(world.db, "SELECT count(*) FROM studio.package") == 0


def test_the_worker_makes_the_package_and_removes_the_upload(world: World) -> None:
    job_id = world.queued()
    assert world.run() is True
    state, result, attempts, package_id, upload = world.job(job_id)
    assert (state, attempts) == ("done", 1)
    assert result["ok"] is True and result["sections"] == 4
    assert result["activities"] > 0 and isinstance(result["report"], list)
    assert not world.has_file(upload)
    row = world.db.execute(
        "SELECT p.slug, p.course_link_id, v.version_no, v.author_sub, v.validation_state "
        "FROM studio.package p JOIN studio.package_version v ON v.id = p.current_version_id "
        "WHERE p.id = %s",
        (package_id,),
    ).fetchone()
    assert row == ("from-backup", world.link, 1, "mentor-1", "queued")
    audit = world.db.execute(
        "SELECT module, actor, action, lti_context_id, object_ids FROM shared.audit_log"
    ).fetchall()
    assert audit == [
        (
            "studio",
            "mentor-1",
            "package.create",
            "42",
            {"package_id": str(package_id), "version": 1},
        )
    ]
    assert world.run() is False


def test_without_a_name_the_package_takes_the_courses_own(world: World) -> None:
    job_id = world.queued(slug="")
    world.run()
    package_id = world.job(job_id)[3]
    slug = one(world.db, "SELECT slug FROM studio.package WHERE id = %s", package_id)
    assert slug


def test_a_file_that_is_not_a_backup_fails_with_a_sentence(world: World) -> None:
    job_id = world.queued(data=b"not a backup")
    assert world.run() is True
    state, result, _, package_id, upload = world.job(job_id)
    assert (state, package_id) == ("failed", None)
    assert "upload.mbz" in result["messages"][0]
    assert not world.has_file(upload)


def test_activities_sharing_one_h5p_cannot_fill_the_package_folder(
    world: World, tmp_path: Path
) -> None:
    """Review of #726: one stored `.h5p` named by many activities would be written once for each."""
    from test_reverse_h5pactivity import big_h5p, files_of, many_practice, pack

    backup = pack(
        tmp_path, files_of(many_practice(tmp_path / "pkg", big_h5p(400_000), 4))
    )
    job_id = world.queued(data=backup.read_bytes())
    settings = Settings.from_env({"STUDIO_MAX_UNZIPPED_MB": "1"})
    assert (
        import_queue.process_one(world.db, world.store, settings, worker_id="w") is True
    )
    state, result, _, package_id, upload = world.job(job_id)
    assert (state, package_id) == ("failed", None)
    assert "practice" in result["messages"][0]
    assert one(world.db, "SELECT count(*) FROM studio.package") == 0
    assert not world.has_file(upload)


def test_a_name_that_is_taken_fails_and_leaves_no_file(world: World) -> None:
    first = world.queued()
    world.run()
    second = world.queued()
    world.run()
    state, result, _, _, _ = world.job(second)
    assert world.job(first)[0] == "done" and state == "failed"
    assert result["messages"] == [messages.STORE_SLUG_TAKEN]
    assert one(world.db, "SELECT count(*) FROM studio.package") == 1
    assert len(list((world.tmp_path / "store" / "packages").rglob("*.zip"))) == 1


def test_an_import_whose_worker_stopped_is_taken_again(world: World) -> None:
    job_id = world.queued()
    taken = import_queue.claim_next(world.db, "worker-a", lease_seconds=60)
    assert taken is not None
    assert world.run("worker-b") is False  # the lease still holds
    world.expire(job_id)
    assert world.run("worker-b") is True
    assert world.job(job_id)[0] == "done" and world.job(job_id)[2] == 2


def test_an_import_that_stops_its_worker_three_times_is_failed(world: World) -> None:
    job_id = world.queued()
    for _ in range(import_queue.MAX_ATTEMPTS):
        assert import_queue.claim_next(world.db, "worker-a", lease_seconds=60)
        world.expire(job_id)
    assert world.run() is False
    state, result, _, _, upload = world.job(job_id)
    assert state == "failed" and result["messages"]
    assert not world.has_file(upload)


def test_a_worker_that_lost_the_import_makes_no_package(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = world.queued()
    real = import_queue.import_mbz

    def taken_meanwhile(*args: Any, **kwargs: Any) -> Any:
        world.db.execute(
            "UPDATE studio.import_job SET claimed_by = 'worker-b' WHERE id = %s",
            (job_id,),
        )
        return real(*args, **kwargs)

    monkeypatch.setattr(import_queue, "import_mbz", taken_meanwhile)
    world.run()
    state, _, _, _, upload = world.job(job_id)
    assert state == "running" and world.has_file(upload)  # worker-b still needs it
    assert one(world.db, "SELECT count(*) FROM studio.package") == 0
    assert not list((world.tmp_path / "store" / "packages").rglob("*.zip"))


def test_the_log_names_the_job_and_no_content(
    world: World, log_stream: io.StringIO
) -> None:
    job_id = world.queued()
    world.run()
    text = log_stream.getvalue()
    assert str(job_id) in text
    assert "mentor-1" not in text and "from-backup" not in text


# --- the upload is removed even when a worker stops right after the job ended (review of #569) ----------


class Stopped(BaseException):
    """A worker process that ends here: nothing after it runs."""


def removed(world: World, job_id: Any) -> Any:
    return one(
        world.db, "SELECT upload_removed FROM studio.import_job WHERE id = %s", job_id
    )


def stops_at_delete(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(key: str) -> None:
        raise Stopped

    monkeypatch.setattr(world.store, "delete", stop)
    with pytest.raises(Stopped):
        world.run()
    monkeypatch.undo()


@pytest.mark.parametrize("data", [None, b"not a backup"], ids=["done", "failed"])
def test_a_later_worker_removes_the_upload_of_a_finished_import(
    world: World, monkeypatch: pytest.MonkeyPatch, data: bytes | None
) -> None:
    job_id = world.queued(data=data)
    stops_at_delete(world, monkeypatch)
    state, _, _, _, upload = world.job(job_id)
    assert state in ("done", "failed")
    assert world.has_file(upload) and removed(world, job_id) is False
    assert world.run("worker-b") is False  # no job left, only the file
    assert not world.has_file(upload) and removed(world, job_id) is True


def test_a_later_worker_removes_the_upload_of_an_import_that_was_given_up(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = world.queued()
    for _ in range(import_queue.MAX_ATTEMPTS):
        import_queue.claim_next(world.db, "worker-a", lease_seconds=60)
        world.expire(job_id)
    stops_at_delete(world, monkeypatch)
    upload = world.job(job_id)[4]
    assert world.job(job_id)[0] == "failed" and world.has_file(upload)
    world.run("worker-b")
    assert not world.has_file(upload) and removed(world, job_id) is True


def test_an_upload_the_storage_cannot_delete_is_tried_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = world.queued()

    def fail(key: str) -> None:
        raise StorageError("down")

    monkeypatch.setattr(world.store, "delete", fail)
    assert world.run() is True
    assert world.job(job_id)[0] == "done" and removed(world, job_id) is False
    monkeypatch.undo()
    world.run()
    assert removed(world, job_id) is True


# --- queuing an import when the database fails (review of #569) ---------------------------------------


class ReplyLost:
    """A connection that loses the reply: the insert is committed, and then the caller gets an error."""

    def __init__(self, db: Any) -> None:
        self.db = db
        self.in_transaction = False

    def execute(self, *args: Any) -> Any:
        result = self.db.execute(*args)
        if not self.in_transaction:  # autocommit: the statement is its own commit
            raise psycopg.OperationalError("connection lost")
        return result

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.in_transaction = True
        with self.db.transaction():
            yield
        raise psycopg.OperationalError("connection lost")


def uploads(world: World) -> list[Path]:
    return list((world.tmp_path / "store").rglob("upload.mbz"))


def backup(world: World) -> Path:
    archive = world.tmp_path / "upload.mbz"
    archive.write_bytes(build_mbz(B82, now=NOW))
    return archive


def test_a_queued_import_keeps_its_upload_when_the_commit_reply_is_lost(
    world: World,
) -> None:
    with pytest.raises(PackageStoreError):
        import_queue.request_import(
            ReplyLost(world.db),  # type: ignore[arg-type]
            world.store,
            world.link,
            "from-backup",
            backup(world),
            AUTHOR,
            context_id="42",
        )
    job_id = one(world.db, "SELECT id FROM studio.import_job")
    assert world.has_file(world.job(job_id)[4])
    assert world.run() is True
    assert world.job(job_id)[0] == "done"


def test_an_import_that_was_not_queued_leaves_no_upload(world: World) -> None:
    with pytest.raises(PackageStoreError):
        import_queue.request_import(
            world.db,
            world.store,
            uuid4(),  # no such course: the insert is rolled back
            "from-backup",
            backup(world),
            AUTHOR,
            context_id="42",
        )
    assert one(world.db, "SELECT count(*) FROM studio.import_job") == 0
    assert uploads(world) == []


def test_a_name_asked_for_is_also_the_one_in_course_yaml(world: World) -> None:
    job_id = world.queued(slug="my-course")
    world.run()
    package_id = world.job(job_id)[3]
    found = import_queue.find_import(world.db, job_id)
    assert found is not None
    assert (found.state, found.package_id, found.slug) == (
        "done",
        package_id,
        "my-course",
    )
    assert found.summary is not None and found.summary["sections"] == 4
    key = one(
        world.db,
        "SELECT storage_path FROM studio.package_version WHERE package_id = %s",
        package_id,
    )
    with zipfile.ZipFile(world.tmp_path / "store" / key) as stored:
        course = yaml.safe_load(stored.read("course.yaml"))
    assert course["course"]["slug"] == "my-course"


def test_a_job_that_is_not_there_is_none(world: World) -> None:
    assert import_queue.find_import(world.db, uuid4()) is None

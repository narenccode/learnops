"""FR-S-06, FR-S-09: the build queue in PostgreSQL (design section 12 item 12).

The rows of `studio.build` are the queue. A worker claims one with `FOR UPDATE SKIP LOCKED`, holds it for
a lease, renews the lease with a heartbeat, and a job whose lease ran out can be taken again. These run
only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py);
without it they are skipped and show nothing about the SQL.
"""

from __future__ import annotations

import threading
from typing import Any

import psycopg
import pytest

from studio import builds
from studio.builds import MAX_ATTEMPTS, Job
from test_studio_migration import (
    URL,
    build,
    needs_database,
    one,
    package,
    version,
)

LEASE = 60.0


@pytest.fixture
def version_id(db: Any, course: Any) -> Any:
    return version(db, package(db, course(db)))


def row(db: Any, build_id: Any) -> Any:
    found = db.execute(
        "SELECT state, claimed_by, attempts, mbz_path, mbz_sha256, result, restore_state, "
        "finished_at, lease_expires_at FROM studio.build WHERE id = %s",
        (build_id,),
    ).fetchone()
    assert found is not None
    return found


def expire(db: Any, build_id: Any) -> None:
    db.execute(
        "UPDATE studio.build SET lease_expires_at = now() - interval '1 second' WHERE id = %s",
        (build_id,),
    )


@needs_database
def test_the_oldest_queued_build_is_claimed_first_and_becomes_running(
    db: Any, version_id: Any
) -> None:
    first = build(db, version_id)
    second = build(db, version_id)
    job = builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    assert isinstance(job, Job)
    assert job.id == first
    state, claimed_by, attempts, *_ = row(db, first)
    assert (state, claimed_by, attempts) == ("running", "worker-a", 1)
    assert one(
        db, "SELECT lease_expires_at > now() FROM studio.build WHERE id = %s", first
    )
    other = builds.claim_next(db, "worker-b", lease_seconds=LEASE)
    assert other is not None and other.id == second
    assert builds.claim_next(db, "worker-a", lease_seconds=LEASE) is None


@needs_database
def test_a_claim_carries_the_mode_and_the_stored_version_to_build(
    db: Any, course: Any
) -> None:
    package_id = package(db, course(db))
    v1 = version(
        db, package_id, storage_path="packages/p/v1-aaaa.zip", content_hash="a" * 64
    )
    v2 = version(
        db,
        package_id,
        version_no=2,
        storage_path="packages/p/v2-bbbb.zip",
        content_hash="b" * 64,
    )
    build(db, v1, mode="sections-only")
    job = builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    assert job is not None
    assert (job.mode, job.storage_path, job.content_hash) == (
        "sections-only",
        "packages/p/v1-aaaa.zip",
        "a" * 64,
    )
    build(db, v2)
    job = builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    assert job is not None
    assert (job.storage_path, job.content_hash) == ("packages/p/v2-bbbb.zip", "b" * 64)


@needs_database
def test_a_running_build_with_a_live_lease_is_not_taken(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    assert builds.claim_next(db, "worker-a", lease_seconds=LEASE) is not None
    assert builds.claim_next(db, "worker-b", lease_seconds=LEASE) is None
    assert row(db, build_id)[1] == "worker-a"


@needs_database
def test_a_build_whose_lease_ran_out_is_taken_again_by_another_worker(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    expire(db, build_id)
    job = builds.claim_next(db, "worker-b", lease_seconds=LEASE)
    assert job is not None and job.id == build_id
    state, claimed_by, attempts, *_ = row(db, build_id)
    assert (state, claimed_by, attempts) == ("running", "worker-b", 2)


@needs_database
def test_the_worker_that_lost_its_lease_can_no_longer_change_the_build(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    expire(db, build_id)
    builds.claim_next(db, "worker-b", lease_seconds=LEASE)
    assert not builds.heartbeat(db, build_id, "worker-a", lease_seconds=LEASE)
    assert not builds.finish_generated(
        db,
        build_id,
        "worker-a",
        mbz_path="builds/x/y.mbz",
        mbz_sha256="c" * 64,
        size_bytes=5,
    )
    assert not builds.finish_failed(db, build_id, "worker-a", ["too late"])
    state, claimed_by, *_ = row(db, build_id)
    assert (state, claimed_by) == ("running", "worker-b")


@needs_database
def test_a_build_that_keeps_losing_its_worker_is_failed_and_not_tried_again(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    for number in range(MAX_ATTEMPTS):
        job = builds.claim_next(db, f"worker-{number}", lease_seconds=LEASE)
        assert job is not None
        expire(db, build_id)
    assert builds.claim_next(db, "worker-z", lease_seconds=LEASE) is None
    state, _, attempts, mbz_path, _, result, restore, finished, _ = row(db, build_id)
    assert state == "failed"
    assert attempts == MAX_ATTEMPTS
    assert mbz_path is None and restore == "pending" and finished is not None
    assert result["messages"], "the build page needs a sentence that says what to do"


@needs_database
def test_a_heartbeat_extends_the_lease_of_its_owner_only(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    builds.claim_next(db, "worker-a", lease_seconds=5.0)
    before = one(
        db, "SELECT lease_expires_at FROM studio.build WHERE id = %s", build_id
    )
    assert builds.heartbeat(db, build_id, "worker-a", lease_seconds=3600.0)
    after = one(db, "SELECT lease_expires_at FROM studio.build WHERE id = %s", build_id)
    assert after > before
    assert not builds.heartbeat(db, build_id, "worker-b", lease_seconds=3600.0)
    assert (
        one(db, "SELECT lease_expires_at FROM studio.build WHERE id = %s", build_id)
        == after
    )


@needs_database
def test_a_generated_build_keeps_its_file_and_waits_for_the_restore_test(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    assert builds.finish_generated(
        db,
        build_id,
        "worker-a",
        mbz_path=f"builds/{build_id}/abc.mbz",
        mbz_sha256="d" * 64,
        size_bytes=1234,
    )
    state, _, _, mbz_path, digest, result, restore, finished, lease = row(db, build_id)
    assert state == "generated"
    assert (mbz_path, digest) == (f"builds/{build_id}/abc.mbz", "d" * 64)
    assert result == {"size_bytes": 1234}
    assert restore == "pending"  # generated is not success (module rule 1)
    assert finished is not None and lease is None
    assert builds.claim_next(db, "worker-a", lease_seconds=LEASE) is None


@needs_database
def test_a_failed_build_keeps_its_messages_and_no_file(
    db: Any, version_id: Any
) -> None:
    build_id = build(db, version_id)
    builds.claim_next(db, "worker-a", lease_seconds=LEASE)
    assert builds.finish_failed(
        db, build_id, "worker-a", ["Fix week 1.", "Fix week 2."]
    )
    state, _, _, mbz_path, digest, result, restore, finished, lease = row(db, build_id)
    assert (state, mbz_path, digest) == ("failed", None, None)
    assert result == {"messages": ["Fix week 1.", "Fix week 2."]}
    assert restore == "pending" and finished is not None and lease is None


@needs_database
def test_a_build_another_worker_is_claiming_right_now_is_passed_over_not_waited_for(
    db: Any, version_id: Any
) -> None:
    first = build(db, version_id)
    second = build(db, version_id)
    with psycopg.connect(URL, autocommit=True) as other:
        other.execute(
            "SET lock_timeout = '2s'"
        )  # a worker that waits for the lock fails here
        with db.transaction():
            # worker-a is in the middle of its claim: it holds the lock of the oldest build
            db.execute("SELECT id FROM studio.build WHERE id = %s FOR UPDATE", (first,))
            job = builds.claim_next(other, "worker-b", lease_seconds=LEASE)
    assert job is not None and job.id == second


@needs_database
def test_two_workers_at_once_never_take_the_same_build(
    db: Any, version_id: Any
) -> None:
    ids = {build(db, version_id) for _ in range(8)}
    taken: list[Any] = []
    guard = threading.Lock()

    def work(name: str) -> None:
        with psycopg.connect(URL, autocommit=True) as connection:
            while (
                job := builds.claim_next(connection, name, lease_seconds=LEASE)
            ) is not None:
                with guard:
                    taken.append(job.id)

    threads = [threading.Thread(target=work, args=(f"worker-{n}",)) for n in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert sorted(taken, key=str) == sorted(ids, key=str)  # each exactly once

"""The job SQL on PostgreSQL 16. Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from video.jobs import runner
from video.jobs.pipeline import StepFailed
from video.jobs.store import JobStore

URL = os.environ.get("TEST_DATABASE_URL", "")
REPO = Path(__file__).resolve().parents[4]
SHARED = REPO / "libs/db_migrate/migrations/shared"
VIDEO = REPO / "modules/video/migrations"

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def db() -> Iterator[Any]:
    import psycopg

    with psycopg.connect(URL, autocommit=True) as connection:
        count = connection.execute(
            "SELECT count(*) FROM pg_namespace WHERE nspname IN ('shared', 'video')"
        ).fetchone()[0]
        if count:
            pytest.fail(
                "TEST_DATABASE_URL must name an EMPTY throwaway database; refusing to run"
            )
        connection.execute("CREATE SCHEMA shared")
        try:
            connection.execute(
                (SHARED / "0002_audit_log.up.sql").read_text(encoding="utf-8")
            )
            for script in sorted(VIDEO.glob("*.up.sql")):
                connection.execute(script.read_text(encoding="utf-8"))
            yield connection
        finally:
            connection.execute("DROP SCHEMA IF EXISTS video CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS shared CASCADE")


def add_job(db: Any, max_attempts: int = 3, upload: bool = True) -> str:
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state) "
        "VALUES ('intro', '01-basics/' || gen_random_uuid(), '42', 'https://moodle.invalid', 'T', "
        "'upload', 'queued') RETURNING id"
    ).fetchone()[0]
    if upload:
        db.execute(
            "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, offset_bytes, storage_key, "
            "state, iss, lti_context_id, completed_at) VALUES (%s, gen_random_uuid()::text, 'main', 1, 1, "
            "'.pending/uploads/a', 'complete', 'https://moodle.invalid', '42', now())",
            (lesson,),
        )
    return db.execute(
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
        "VALUES (%s, 'process', 'queued', '1.0.0', %s) RETURNING id",
        (lesson, max_attempts),
    ).fetchone()[0]


def row(db: Any, sql: str) -> Any:
    return db.execute(sql).fetchone()


def test_a_job_that_succeeds_makes_the_lesson_ready_and_is_audited(db: Any) -> None:
    add_job(db)
    assert runner.run_one(JobStore(db), lambda name, lesson: "succeeded", "w1") is True
    assert row(db, "SELECT state, attempts, locked_by FROM video.job") == (
        "succeeded",
        1,
        None,
    )
    assert row(db, "SELECT state, pipeline_version FROM video.lesson") == (
        "ready",
        "1.0.0",
    )
    assert row(db, "SELECT count(*) FROM video.step WHERE state = 'succeeded'") == (7,)
    actions = db.execute(
        "SELECT action, actor, iss, lti_context_id FROM shared.audit_log ORDER BY id"
    ).fetchall()
    assert [a[0] for a in actions] == ["job.claim", "job.succeed"]
    assert actions[0][1:] == ("system:video-worker", "https://moodle.invalid", "42")
    assert runner.run_one(JobStore(db), lambda name, lesson: "succeeded", "w1") is False


def test_a_failed_job_is_queued_for_later_and_then_fails_for_good(db: Any) -> None:
    add_job(db, max_attempts=2)

    def fail(name: str, lesson: Any) -> str:
        raise StepFailed("No. Try again.")

    store = JobStore(db)
    assert runner.run_one(store, fail, "w1")
    assert row(db, "SELECT state, run_after > now() FROM video.job") == ("queued", True)
    assert runner.run_one(store, fail, "w1") is False  # not due yet
    db.execute("UPDATE video.job SET run_after = now()")
    assert runner.run_one(store, fail, "w1")
    assert row(db, "SELECT state, attempts, error_message FROM video.job") == (
        "failed",
        2,
        "No. Try again.",
    )
    assert row(db, "SELECT state FROM video.lesson") == ("failed",)
    assert row(db, "SELECT attempts FROM video.step WHERE name = 'transcode'") == (2,)


def test_the_lesson_read_holds_the_finished_main_upload(db: Any) -> None:
    add_job(db)
    store = JobStore(db)
    job = store.claim("w1")
    assert (
        job is not None
        and store.lesson(job.lesson_id).source_key == ".pending/uploads/a"
    )


def add_optional_upload(db: Any, role: str, key: str, state: str = "complete") -> None:
    db.execute(
        "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, offset_bytes, storage_key, "
        "state, iss, lti_context_id, completed_at) SELECT id, gen_random_uuid()::text, %s, 1, 1, %s, %s, "
        "'https://moodle.invalid', '42', now() FROM video.lesson",
        (role, key, state),
    )


def test_the_lesson_read_holds_the_finished_camera_and_screen_uploads(db: Any) -> None:
    add_job(db)
    add_optional_upload(db, "camera", ".pending/uploads/cam")
    add_optional_upload(db, "screen", ".pending/uploads/scr")
    job = JobStore(db).claim("w1")
    assert job is not None
    lesson = JobStore(db).lesson(job.lesson_id)
    assert (lesson.camera_key, lesson.screen_key) == (
        ".pending/uploads/cam",
        ".pending/uploads/scr",
    )
    assert lesson.source_key == ".pending/uploads/a"


def test_an_unfinished_or_missing_optional_upload_is_none(db: Any) -> None:
    add_job(db)
    add_optional_upload(db, "camera", ".pending/uploads/cam", state="in_progress")
    job = JobStore(db).claim("w1")
    assert job is not None
    lesson = JobStore(db).lesson(job.lesson_id)
    assert (lesson.camera_key, lesson.screen_key) == (None, None)


def test_two_workers_never_claim_the_same_job(db: Any) -> None:
    add_job(db)
    assert JobStore(db).claim("w1") is not None
    assert JobStore(db).claim("w2") is None


def test_a_job_left_running_is_recovered_and_only_its_new_holder_may_finish_it(
    db: Any,
) -> None:
    add_job(db)
    store = JobStore(db)
    job = store.claim("w1")
    assert job is not None and store.recover_stale(3600) == 0
    db.execute("UPDATE video.job SET locked_at = now() - interval '2 hours'")
    assert store.recover_stale(3600) == 1
    assert row(db, "SELECT state, locked_by FROM video.job") == ("queued", None)
    store.succeed(
        job, store.lesson(job.lesson_id), "w1"
    )  # too late: not the holder any more
    assert row(db, "SELECT state FROM video.job") == ("queued",)


def test_a_worker_that_lost_its_job_cannot_touch_the_steps(db: Any) -> None:
    add_job(db)
    store = JobStore(db)
    job = store.claim("w1")
    assert job is not None
    store.step_started(job.id, "transcode", "w1")
    store.step_finished(job.id, "transcode", "w1", "succeeded", None)
    db.execute("UPDATE video.job SET locked_by = 'w2'")
    store.step_started(job.id, "transcode", "w1")
    store.step_finished(job.id, "transcode", "w1", "failed", "late")
    store.step_started(job.id, "transcribe", "w1")
    assert db.execute("SELECT name, state, attempts FROM video.step").fetchall() == [
        ("transcode", "succeeded", 1)
    ]
    assert (
        store.heartbeat(job.id, "w1") is False and store.heartbeat(job.id, "w2") is True
    )


def test_recovery_fails_a_job_with_no_attempts_left(db: Any) -> None:
    add_job(db, max_attempts=1)
    store = JobStore(db)
    assert store.claim("w1") is not None
    db.execute("UPDATE video.job SET locked_at = now() - interval '2 hours'")
    assert store.recover_stale(3600) == 1
    assert row(db, "SELECT state FROM video.job") == ("failed",)
    assert row(db, "SELECT state FROM video.lesson") == ("failed",)


def test_an_unfinished_upload_is_not_used_and_a_skipped_step_is_not_rerun(
    db: Any,
) -> None:
    add_job(db)
    db.execute("UPDATE video.upload SET state = 'in_progress', completed_at = NULL")
    store = JobStore(db)
    job = store.claim("w1")
    assert job is not None and store.lesson(job.lesson_id).source_key is None
    store.step_started(job.id, "slides", "w1")
    store.step_finished(job.id, "slides", "w1", "skipped", None)
    assert store.succeeded_steps(job.id) == {"slides"}

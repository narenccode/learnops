"""The upload SQL on PostgreSQL 16. Skipped unless TEST_DATABASE_URL names an EMPTY database."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from gateway_session import Principal
from video.uploads.repository import PostgresUploads

URL = os.environ.get("TEST_DATABASE_URL", "")
REPO = Path(__file__).resolve().parents[4]
MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)
TUS = "a" * 32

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
            audit = REPO / "libs/db_migrate/migrations/shared/0002_audit_log.up.sql"
            connection.execute(audit.read_text(encoding="utf-8"))
            for script in sorted((REPO / "modules/video/migrations").glob("*.up.sql")):
                connection.execute(script.read_text(encoding="utf-8"))
            yield connection
        finally:
            connection.execute("DROP SCHEMA IF EXISTS video CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS shared CASCADE")


def uploads() -> PostgresUploads:
    import psycopg

    return PostgresUploads(lambda: psycopg.connect(URL, autocommit=True))


def lesson(db: Any, state: str = "uploading") -> str:
    return str(
        db.execute(
            "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state) "
            "VALUES ('intro', '01-basics/01-welcome', '42', 'https://moodle.invalid', 'Welcome', 'upload', %s) "
            "RETURNING id",
            (state,),
        ).fetchone()[0]
    )


def test_the_lesson_and_upload_are_found_with_their_owner(db: Any) -> None:
    lesson_id = lesson(db)
    found = uploads().lesson(lesson_id)
    assert found and (found.iss, found.context_id, found.state) == (
        "https://moodle.invalid",
        "42",
        "uploading",
    )
    assert uploads().lesson("not-a-uuid") is None
    assert uploads().start(MENTOR, lesson_id, "main", 100, TUS)
    row = uploads().by_tus(TUS)
    assert row and (row.sub, row.context_id, row.state, row.role) == (
        "7",
        "42",
        "in_progress",
        "main",
    )
    assert uploads().by_tus("b" * 32) is None


def test_one_file_per_role_and_only_while_the_lesson_waits_for_one(db: Any) -> None:
    lesson_id = lesson(db)
    assert uploads().start(MENTOR, lesson_id, "main", 100, TUS)
    assert not uploads().start(MENTOR, lesson_id, "main", 100, "b" * 32)
    assert uploads().start(MENTOR, lesson_id, "camera", 100, "c" * 32)
    db.execute("UPDATE video.lesson SET state = 'queued' WHERE id = %s", (lesson_id,))
    assert not uploads().start(MENTOR, lesson_id, "screen", 100, "d" * 32)


def test_the_resume_point_never_passes_the_size(db: Any) -> None:
    lesson_id = lesson(db)
    uploads().start(MENTOR, lesson_id, "main", 100, TUS)
    uploads().touch(TUS, 60)
    assert db.execute("SELECT offset_bytes FROM video.upload").fetchone()[0] == 60
    uploads().touch(TUS, 500)
    assert db.execute("SELECT offset_bytes FROM video.upload").fetchone()[0] == 100


def test_a_finished_main_file_queues_the_lesson_once_and_is_audited(db: Any) -> None:
    lesson_id = lesson(db)
    uploads().start(MENTOR, lesson_id, "main", 100, TUS)
    assert uploads().finish(TUS, f"raw/{lesson_id}/main.mp4")
    assert not uploads().finish(
        TUS, f"raw/{lesson_id}/main.mp4"
    )  # a repeated hook changes nothing
    assert db.execute("SELECT state FROM video.lesson").fetchone()[0] == "queued"
    jobs = db.execute(
        "SELECT kind, state FROM video.job WHERE lesson_id = %s", (lesson_id,)
    ).fetchall()
    assert jobs == [("process", "queued")]
    key, state = db.execute("SELECT storage_key, state FROM video.upload").fetchone()
    assert (key, state) == (f"raw/{lesson_id}/main.mp4", "complete")
    actions = [
        r[0]
        for r in db.execute(
            "SELECT action FROM shared.audit_log ORDER BY id"
        ).fetchall()
    ]
    assert actions == ["upload.start", "upload.complete"]


def test_a_finished_camera_file_does_not_queue_processing(db: Any) -> None:
    lesson_id = lesson(db)
    uploads().start(MENTOR, lesson_id, "camera", 100, TUS)
    uploads().finish(TUS, f"raw/{lesson_id}/camera.mp4")
    assert db.execute("SELECT state FROM video.lesson").fetchone()[0] == "uploading"
    assert db.execute("SELECT count(*) FROM video.job").fetchone()[0] == 0


def test_a_stopped_upload_can_be_started_again(db: Any) -> None:
    lesson_id = lesson(db)
    uploads().start(MENTOR, lesson_id, "main", 100, TUS)
    uploads().abort(TUS)
    uploads().abort(TUS)  # a repeated hook changes nothing
    assert db.execute("SELECT state FROM video.upload").fetchone()[0] == "aborted"
    assert uploads().start(MENTOR, lesson_id, "main", 100, "b" * 32)
    assert [
        r[0]
        for r in db.execute(
            "SELECT action FROM shared.audit_log ORDER BY id"
        ).fetchall()
    ] == [
        "upload.start",
        "upload.abort",
        "upload.start",
    ]


def test_a_raw_file_is_owned_only_by_a_completed_upload_that_recorded_it(
    db: Any,
) -> None:
    lesson_id = lesson(db)
    other = "b" * 32
    key = f"raw/{lesson_id}/main.mp4"
    uploads().start(MENTOR, lesson_id, "main", 100, TUS)
    assert not uploads().file_owned(key, TUS)  # only itself
    uploads().abort(TUS)
    uploads().start(MENTOR, lesson_id, "main", 100, other)
    assert not uploads().file_owned(key, TUS)  # in progress: it has recorded no file
    assert uploads().finish(other, key)
    assert uploads().file_owned(key, TUS)
    assert not uploads().file_owned(
        key, other
    )  # its own row does not count against itself
    assert not uploads().file_owned(f"raw/{lesson_id}/camera.mp4", TUS)

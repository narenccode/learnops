"""The intake's SQL on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from video.bbb.repository import Course, PostgresRepository

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

REPO = Path(__file__).resolve().parents[4]
SHARED = REPO / "libs/db_migrate/migrations/shared"
VIDEO = REPO / "modules/video/migrations"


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
            for script in [
                *sorted(SHARED.glob("*.up.sql")),
                *sorted(VIDEO.glob("*.up.sql")),
            ]:
                connection.execute(script.read_text(encoding="utf-8"))
            yield connection
        finally:
            connection.execute("DROP SCHEMA IF EXISTS video CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS shared CASCADE")


def test_a_recording_becomes_a_lesson_an_upload_and_one_job(db: Any) -> None:
    db.execute(
        "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id, "
        "course_shortname) VALUES ('https://moodle.invalid', '7', 'site', 7, 'AI 101')"
    )
    repo = PostgresRepository(db)
    assert repo.courses(7) == [("https://moodle.invalid", "7", "AI 101")]
    course = Course("https://moodle.invalid", "7", "ai-101")
    lesson_id = repo.next_lesson_id("ai-101", "all", "intro")
    assert lesson_id == "live-all/01-intro"
    lesson = repo.create("abc-1", course, lesson_id, "Intro")
    assert repo.lesson("abc-1") == lesson
    assert repo.next_lesson_id("ai-101", "all", "more") == "live-all/02-more"
    repo.queue(lesson, "abc-1", f"raw/{lesson.id}/main.mp4", 5)
    repo.queue(
        lesson, "abc-1", f"raw/{lesson.id}/main.mp4", 5
    )  # a second run adds nothing
    assert db.execute("SELECT kind, state FROM video.job").fetchall() == [
        ("process", "queued")
    ]
    assert db.execute("SELECT count(*) FROM video.upload").fetchone() == (1,)
    assert [
        r[0] for r in db.execute("SELECT action FROM shared.audit_log ORDER BY action")
    ] == [
        "lesson.create",
        "lesson.queue",
    ]


def test_one_row_holds_the_last_successful_poll(db: Any) -> None:
    repo = PostgresRepository(db)
    assert repo.last_poll() is None
    repo.poll_succeeded()
    first = repo.last_poll()
    repo.poll_succeeded()
    second = repo.last_poll()
    assert first and second and second > first
    assert db.execute(
        "SELECT kind, count(*) FROM video.job GROUP BY kind"
    ).fetchall() == [("bbb_poll", 1)]

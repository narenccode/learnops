"""The intake's SQL on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from media_storage.local import LocalStore
from video.bbb import mapping
from video.bbb.client import Recording
from video.bbb.intake import poll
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


def test_two_polls_at_once_take_different_lesson_numbers(db: Any) -> None:
    import threading

    import psycopg

    course = Course("https://moodle.invalid", "7", "ai-101")
    preview = PostgresRepository(db).next_lesson_id("ai-101", "all", "intro")
    assert preview is not None
    made: list[str] = []
    with (
        psycopg.connect(URL, autocommit=True) as first,
        psycopg.connect(URL, autocommit=True) as second,
    ):

        def take(connection: Any, record: str) -> None:
            lesson = PostgresRepository(connection).create(record, course, preview, "T")
            assert lesson is not None
            made.append(lesson.lesson_id)

        other = threading.Thread(target=take, args=(second, "rec-2"))
        with first.transaction():  # the first poll holds the lock until this ends
            take(first, "rec-1")
            other.start()
            other.join(timeout=1)
            assert made == ["live-all/01-intro"]
        other.join(timeout=10)
    assert made == ["live-all/01-intro", "live-all/02-intro"]


def test_the_same_recording_is_created_once(db: Any) -> None:
    course = Course("https://moodle.invalid", "7", "ai-101")
    repo = PostgresRepository(db)
    first = repo.create("rec-1", course, "live-all/01-intro", "T")
    assert repo.create("rec-1", course, "live-all/01-intro", "T") == first
    assert db.execute("SELECT count(*) FROM video.lesson").fetchone() == (1,)


def test_two_polls_download_one_recording_once(db: Any, tmp_path: Path) -> None:
    import threading

    import psycopg

    db.execute(
        "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id, "
        "course_shortname) VALUES ('https://moodle.invalid', '7', 'site', 7, 'AI 101')"
    )
    recording = Recording(
        "rec-1", "Intro", "https://bbb.invalid/a.mp4", {mapping.COURSE_ID_KEY: "7"}
    )
    started, release = threading.Event(), threading.Event()
    downloads: list[str] = []

    class Slow:
        def recordings(self) -> list[Recording]:
            return [recording]

        def on_server(self, url: str) -> bool:
            return True

        def video_file(self, url: str) -> str:
            return url  # already a video file address, as the intake expects after the page lookup

        def download(self, url: str, destination: Path) -> None:
            downloads.append(url)
            started.set()
            release.wait(timeout=10)
            destination.write_bytes(b"video")

    store = LocalStore(tmp_path / "media")
    results: list[tuple[int, int]] = []
    with (
        psycopg.connect(URL, autocommit=True) as first,
        psycopg.connect(URL, autocommit=True) as second,
    ):
        one = threading.Thread(
            target=lambda: results.append(
                poll(Slow(), PostgresRepository(first), store, lambda text: None)
            )
        )
        one.start()
        assert started.wait(timeout=10)
        assert poll(Slow(), PostgresRepository(second), store, lambda text: None) == (
            0,
            0,
        )
        release.set()
        one.join(timeout=10)
    assert results == [(1, 0)] and len(downloads) == 1
    assert db.execute("SELECT count(*) FROM video.job").fetchone() == (1,)


def _lesson(db: Any, record: str = "abc-1") -> Any:
    db.execute(
        "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id, "
        "course_shortname) VALUES ('https://moodle.invalid', '7', 'site', 7, 'AI 101') "
        "ON CONFLICT DO NOTHING"
    )
    repo = PostgresRepository(db)
    course = Course("https://moodle.invalid", "7", "ai-101")
    lesson = repo.create(
        record, course, repo.next_lesson_id("ai-101", "all", "intro"), "Intro"
    )
    assert lesson is not None
    return repo, lesson


def test_three_failed_downloads_give_the_recording_up(db: Any) -> None:
    repo, lesson = _lesson(db)
    assert [repo.failed(lesson) for _ in range(3)] == [False, False, True]
    assert repo.gave_up(lesson)
    assert repo.given_up() == [("abc-1", "courses/ai-101/live-all/01-intro")]
    assert db.execute("SELECT count(*), max(attempts) FROM video.job").fetchone() == (
        1,
        3,
    )
    # a worker only claims process and reprocess jobs, so this row is never run
    assert db.execute("SELECT kind, state FROM video.job").fetchone() == (
        "bbb_intake",
        "failed",
    )


def test_a_reset_recording_is_tried_again_and_a_queued_one_closes_its_row(
    db: Any,
) -> None:
    repo, lesson = _lesson(db)
    for _ in range(3):
        repo.failed(lesson)
    db.execute(
        "UPDATE video.job SET state = 'queued', attempts = 0, finished_at = NULL "
        "WHERE kind = 'bbb_intake'"
    )
    assert not repo.gave_up(lesson) and repo.given_up() == []
    repo.queue(lesson, "abc-1", "raw/x/main.mp4", 5)
    assert db.execute("SELECT kind, state FROM video.job ORDER BY kind").fetchall() == [
        ("bbb_intake", "succeeded"),
        ("process", "queued"),
    ]


def test_a_lesson_left_uploading_for_a_day_is_listed_unless_given_up(db: Any) -> None:
    repo, lesson = _lesson(db)
    assert repo.stuck() == []
    db.execute("UPDATE video.lesson SET created_at = now() - interval '25 hours'")
    assert repo.stuck() == [("abc-1", "courses/ai-101/live-all/01-intro")]
    for _ in range(3):
        repo.failed(lesson)
    assert repo.stuck() == [] and len(repo.given_up()) == 1

"""The request and the runner's SQL for a re-run, on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from video.jobs.runner import run_one
from video.jobs.store import JobStore
from video.reprocess.cli import main
from video.reprocess.repository import PostgresRepository, Refused

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

REPO = Path(__file__).resolve().parents[4]
FOLDER = "courses/intro/01-a/01-b"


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


def add_lesson(
    db: Any, review: str = "approved", state: str = "ready", source: bool = True
) -> Any:
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "review_state, pipeline_version) VALUES ('intro', '01-a/01-b', '7', 'iss', 'T', 'upload', "
        "%s, %s, '0.9.0') RETURNING id",
        (state, review),
    ).fetchone()[0]
    if source:
        db.execute(
            "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, offset_bytes, storage_key, "
            "state, iss, lti_context_id, completed_at) VALUES (%s, 't', 'main', 1, 1, 'raw/a.mp4', "
            "'complete', 'iss', '7', now())",
            (lesson,),
        )
    return lesson


def lesson_row(db: Any) -> Any:
    return db.execute(
        "SELECT state, review_state, pipeline_version, pending_pipeline_version FROM video.lesson"
    ).fetchone()


def request(db: Any, dry_run: bool = False) -> None:
    PostgresRepository(db).request("intro", "01-a/01-b", "1.0.0", dry_run=dry_run)


@pytest.mark.parametrize(
    ("review", "after"),
    [
        ("approved", ("ready", "approved", "0.9.0", "1.0.0")),
        ("draft", ("ready", "draft", "1.0.0", None)),
    ],
)
def test_a_rerun_keeps_the_lesson_ready_and_waits_if_approved(
    db: Any, review: str, after: tuple[Any, ...]
) -> None:
    add_lesson(db, review)
    request(db)
    states: list[str] = []
    assert run_one(
        JobStore(db), lambda name, lesson: states.append(lesson_row(db)[0]), "w"
    )
    assert set(states) == {"ready"} and lesson_row(db) == after
    assert db.execute("SELECT state FROM video.job").fetchone() == ("succeeded",)


def test_a_failed_rerun_leaves_the_lesson_as_it_was(db: Any) -> None:
    from video.jobs.pipeline import StepFailed

    add_lesson(db)
    request(db)
    db.execute("UPDATE video.job SET max_attempts = 1")

    def broken(name: str, lesson: Any) -> None:
        raise StepFailed("No.")

    run_one(JobStore(db), broken, "w")
    assert lesson_row(db) == ("ready", "approved", "0.9.0", None)
    assert db.execute("SELECT state FROM video.job").fetchone() == ("failed",)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"state": "processing"}, "not ready"),
        ({"source": False}, "raw upload"),
    ],
)
def test_what_cannot_be_rerun_is_refused(
    db: Any, change: dict[str, Any], message: str
) -> None:
    add_lesson(db, **change)
    with pytest.raises(Refused, match=message):
        request(db)
    assert db.execute("SELECT count(*) FROM video.job").fetchone() == (0,)


def test_one_job_at_a_time_and_a_dry_run_changes_nothing(db: Any) -> None:
    add_lesson(db)
    request(db, dry_run=True)
    assert db.execute("SELECT count(*) FROM video.job").fetchone() == (0,)
    env = {"VIDEO_DATABASE_URL": URL}
    assert main([FOLDER], env=env) == 0
    assert main([FOLDER], env=env) == 1
    assert db.execute("SELECT kind, state FROM video.job").fetchall() == [
        ("reprocess", "queued")
    ]
    assert db.execute("SELECT action FROM shared.audit_log").fetchall() == [
        ("lesson.reprocess",)
    ]

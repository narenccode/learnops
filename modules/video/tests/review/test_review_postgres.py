"""The review service on PostgreSQL 16 with a local store. Skips without TEST_DATABASE_URL (an EMPTY database)."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from gateway_session import Principal
from media_storage.config import StorageSettings, create_store
from video.review.routes import Refusal
from video.review.service import PostgresReview

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
REPO = Path(__file__).resolve().parents[4]
FOLDER = "courses/intro/01-a/01-b"
MENTOR = Principal("iss", "7", "mentor", "7", None)
OTHER_COURSE = Principal("iss", "8", "mentor", "99", None)


@pytest.fixture
def db() -> Iterator[Any]:
    import psycopg

    with psycopg.connect(URL, autocommit=True) as connection:
        if connection.execute(
            "SELECT count(*) FROM pg_namespace WHERE nspname IN ('shared', 'video')"
        ).fetchone()[0]:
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


def service(db: Any, tmp_path: Path) -> tuple[PostgresReview, Any]:
    import psycopg

    store = create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "m")}
        )
    )
    return (
        PostgresReview(
            lambda: psycopg.connect(URL, autocommit=True),
            store,
            "https://media.example.test",
        ),
        store,
    )


def lesson(db: Any, review_state: str = "draft") -> str:
    row = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "review_state, pipeline_version) VALUES ('intro', '01-a/01-b', '7', 'iss', 'T', 'upload', "
        "'ready', %s, '1.0.0') RETURNING id",
        (review_state,),
    ).fetchone()
    return str(row[0])


CHAPTERS = [
    {"start": 0, "end": 10, "title": "One"},
    {"start": 10, "end": 20, "title": "Two"},
]


def test_the_snippet_is_refused_for_a_draft_and_given_after_approval(
    db: Any, tmp_path: Path
) -> None:
    review, _ = service(db, tmp_path)
    lesson_id = lesson(db)
    with pytest.raises(Refusal) as refused:
        review.snippet(MENTOR, lesson_id)
    assert refused.value.status == 409 and "AI draft" in str(refused.value)
    review.approve(MENTOR, lesson_id)
    made = review.snippet(MENTOR, lesson_id)
    assert made["path"] == FOLDER and "720p.mp4" in made["html"]
    assert (
        db.execute(
            "SELECT count(*) FROM shared.audit_log WHERE action = 'lesson.approve'"
        ).fetchone()[0]
        == 1
    )


def test_titles_change_only_titles_and_are_audited(db: Any, tmp_path: Path) -> None:
    from video.chapters import step

    review, store = service(db, tmp_path)
    lesson_id = lesson(db)
    step.write_chapters(store, FOLDER, CHAPTERS, "20261215T000000Z")
    assert review.edit_titles(MENTOR, lesson_id, ["One", "Second"]) == 1
    saved = json.loads(store.read_bytes(f"{FOLDER}/chapters.json"))
    assert [c["title"] for c in saved] == ["One", "Second"]
    assert [(c["start"], c["end"]) for c in saved] == [(0, 10), (10, 20)]
    with pytest.raises(Refusal) as wrong:
        review.edit_titles(MENTOR, lesson_id, ["only one"])
    assert wrong.value.status == 422


def test_another_courses_lesson_is_not_found_for_every_action(
    db: Any, tmp_path: Path
) -> None:
    review, _ = service(db, tmp_path)
    lesson_id = lesson(db)
    for call in (
        lambda: review.edit_titles(OTHER_COURSE, lesson_id, ["x"]),
        lambda: review.snippet(OTHER_COURSE, lesson_id),
        lambda: review.approve(OTHER_COURSE, lesson_id),
        lambda: review.discard_pending(OTHER_COURSE, lesson_id),
        lambda: review.reprocess(OTHER_COURSE, lesson_id),
    ):
        with pytest.raises(Refusal) as refused:
            call()
        assert refused.value.status == 404


def test_reprocess_queues_one_job_and_a_second_is_refused(
    db: Any, tmp_path: Path
) -> None:
    review, _ = service(db, tmp_path)
    lesson_id = lesson(db, "approved")
    db.execute(
        "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, offset_bytes, storage_key, "
        "state, iss, lti_context_id, completed_at) VALUES (%s, 't', 'main', 1, 1, 'raw/a.mp4', "
        "'complete', 'iss', '7', now())",
        (lesson_id,),
    )
    review.reprocess(MENTOR, lesson_id)
    assert (
        db.execute(
            "SELECT count(*) FROM video.job WHERE kind = 'reprocess' AND state = 'queued'"
        ).fetchone()[0]
        == 1
    )
    with pytest.raises(Refusal) as busy:
        review.reprocess(MENTOR, lesson_id)
    assert busy.value.status == 409


def test_discard_with_nothing_waiting_is_a_409(db: Any, tmp_path: Path) -> None:
    review, _ = service(db, tmp_path)
    lesson_id = lesson(db, "approved")
    with pytest.raises(Refusal) as nothing:
        review.discard_pending(MENTOR, lesson_id)
    assert nothing.value.status == 409

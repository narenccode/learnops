"""The checkpoint repository's SQL on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from video.checkpoints.repository import (
    ChapterApproved,
    LessonNotEligible,
    PostgresRepository,
)

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
REPO = Path(__file__).resolve().parents[4]
QUESTIONS = [
    {
        "question": "What does a commit record?",
        "correct_answer": "A snapshot",
        "distractors": ["A branch", "A remote"],
        "explanation": "The lecture says so.",
    }
]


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


def make_lesson(db: Any, *, state: str = "ready", review: str = "approved") -> None:
    db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, "
        "state, review_state, pipeline_version) VALUES ('python-101', '01-intro/02-variables', "
        "'7', 'iss', 'T', 'upload', %s, %s, '1.0.0')",
        (state, review),
    )


def save(repo: PostgresRepository, lesson: Any, **changes: Any) -> None:
    values: dict[str, Any] = {
        "revision": 1,
        "chapter": 1,
        "start": 0.0,
        "end": 60.0,
        "title": "Setup",
        "idnumber": "cp-01-02-r1-01",
        "questions": QUESTIONS,
    } | changes
    repo.save_draft(lesson, **values)


def test_an_approved_ready_lesson_is_found_and_others_are_not(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    found = repo.lesson("python-101", "01-intro/02-variables")
    assert found is not None and found.ready and found.approved
    assert repo.lesson("python-101", "01-intro/09-other") is None


@pytest.mark.parametrize(
    ("state", "review"), [("processing", "approved"), ("ready", "draft")]
)
def test_a_lesson_that_is_not_ready_and_approved_says_so(
    db: Any, state: str, review: str
) -> None:
    make_lesson(db, state=state, review=review)
    found = PostgresRepository(db).lesson("python-101", "01-intro/02-variables")
    assert found is not None and not (found.ready and found.approved)


def test_a_draft_is_saved_and_read_back(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    save(repo, lesson)
    assert [(r.revision, r.chapter, r.state) for r in repo.rows_of(lesson)] == [
        (1, 1, "draft")
    ]
    stored = db.execute("SELECT questions, idnumber FROM video.checkpoint").fetchone()
    assert stored[0] == QUESTIONS and stored[1] == "cp-01-02-r1-01"


def test_drafting_again_replaces_the_row_of_the_same_revision(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    save(repo, lesson)
    save(repo, lesson, title="New title")
    assert db.execute(
        "SELECT count(*), max(title) FROM video.checkpoint"
    ).fetchone() == (
        1,
        "New title",
    )


def test_an_approved_row_is_never_replaced(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    save(repo, lesson)
    db.execute(
        "UPDATE video.checkpoint SET state = 'approved', approved_by_sub = 'm', approved_at = now()"
    )
    with pytest.raises(ChapterApproved):
        save(repo, lesson, title="Changed")
    assert db.execute("SELECT title, state FROM video.checkpoint").fetchone() == (
        "Setup",
        "approved",
    )


def test_a_save_writes_one_audit_entry_without_lesson_text(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    save(repo, lesson)
    rows = db.execute("SELECT action, actor FROM shared.audit_log").fetchall()
    assert rows == [("checkpoint.draft", "system:video-checkpoints")]
    text = str(db.execute("SELECT object_ids FROM shared.audit_log").fetchone())
    assert "snapshot" not in text and "Setup" not in text


def test_remove_deletes_every_row_of_the_lesson_and_counts_them(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    save(repo, lesson)
    save(repo, lesson, chapter=2, idnumber="cp-01-02-r1-02", start=60.0, end=120.0)
    assert repo.remove(lesson, dry_run=True) == 2
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone()[0] == 2
    assert repo.remove(lesson, dry_run=False) == 2
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone()[0] == 0
    actions = [r[0] for r in db.execute("SELECT action FROM shared.audit_log")]
    assert actions.count("checkpoint.remove") == 1


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE video.lesson SET review_state = 'draft'",
        "UPDATE video.lesson SET state = 'processing'",
        "UPDATE video.lesson SET removed_at = now()",
    ],
)
def test_a_lesson_that_stopped_being_eligible_after_the_lookup_is_not_written(
    db: Any, change: str
) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None and lesson.ready and lesson.approved
    db.execute(change)  # the lesson changes between the lookup and the save
    with pytest.raises(LessonNotEligible):
        save(repo, lesson)
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone()[0] == 0


def test_a_lesson_that_does_not_exist_is_not_written(db: Any) -> None:
    from video.checkpoints.repository import LessonRecord

    repo = PostgresRepository(db)
    ghost = LessonRecord("00000000-0000-0000-0000-000000000000", "iss", "7", True, True)
    with pytest.raises(LessonNotEligible):
        save(repo, ghost)


@pytest.mark.parametrize("state", ["dropped", "stale", "approved", "draft"])
def test_save_draft_takes_no_state_so_only_drafts_can_be_written(
    db: Any, state: str
) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    with pytest.raises(TypeError):
        save(repo, lesson, state=state)
    save(repo, lesson)
    assert db.execute("SELECT state FROM video.checkpoint").fetchone() == ("draft",)


def test_drafting_a_dropped_row_again_makes_it_a_draft(db: Any) -> None:
    make_lesson(db)
    repo = PostgresRepository(db)
    lesson = repo.lesson("python-101", "01-intro/02-variables")
    assert lesson is not None
    save(repo, lesson)
    db.execute("UPDATE video.checkpoint SET state = 'dropped', questions = '[]'")
    save(repo, lesson)
    assert db.execute("SELECT state FROM video.checkpoint").fetchone() == ("draft",)

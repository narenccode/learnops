"""Approval SQL on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from media_storage.config import StorageSettings, create_store
from video.approval import core

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

REPO = Path(__file__).resolve().parents[4]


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


def test_approve_records_who_and_takes_the_waiting_version(
    db: Any, tmp_path: Path
) -> None:
    store = create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "m")}
        )
    )
    store.put_bytes(".pending/courses/intro/01-a/01-b/lesson.json", b"{}")
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "review_state, pipeline_version, pending_pipeline_version) VALUES ('intro', '01-a/01-b', '7', "
        "'iss', 'T', 'upload', 'ready', 'approved', '1.0.0', '1.1.0') RETURNING id"
    ).fetchone()[0]
    core.approve(db, store, str(lesson), core.Who("mentor", "iss", "7"))
    row = db.execute(
        "SELECT review_state, approved_by_sub, pipeline_version, pending_pipeline_version FROM video.lesson"
    ).fetchone()
    assert row == ("approved", "mentor", "1.1.0", None)
    assert db.execute("SELECT action FROM shared.audit_log").fetchall() == [
        ("lesson.approve",)
    ]


def test_no_new_run_can_be_queued_while_the_waiting_files_are_deleted(
    db: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import psycopg

    store = create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "m")}
        )
    )
    store.put_bytes(".pending/courses/intro/01-a/01-b/lesson.json", b"{}")
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "review_state, pipeline_version, pending_pipeline_version) VALUES ('intro', '01-a/01-b', '7', "
        "'iss', 'T', 'upload', 'ready', 'approved', '1.0.0', '1.1.0') RETURNING id"
    ).fetchone()[0]
    queue = (
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, attempts, max_attempts) "
        "VALUES (%s, 'reprocess', 'queued', '1.2.0', 0, 3)"
    )
    delete, blocked = store.delete, []

    def delete_while_another_run_is_queued(key: str) -> None:
        with psycopg.connect(URL, autocommit=True) as other:
            other.execute("SET lock_timeout = '500ms'")
            try:
                other.execute(queue, (lesson,))
            except psycopg.errors.LockNotAvailable:
                blocked.append(key)
        delete(key)

    monkeypatch.setattr(store, "delete", delete_while_another_run_is_queued)
    core.discard_pending(db, store, str(lesson), core.Who("mentor", "iss", "7"))
    assert blocked and db.execute("SELECT count(*) FROM video.job").fetchone() == (0,)
    db.execute(queue, (lesson,))  # free again once the discard is committed


def _ready(db: Any, tmp_path: Path, pending: str | None = "1.1.0") -> tuple[Any, str]:
    store = create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "m")}
        )
    )
    store.put_bytes(".pending/courses/intro/01-a/01-b/lesson.json", b"{}")
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "review_state, pipeline_version, pending_pipeline_version) VALUES ('intro', '01-a/01-b', '7', "
        "'iss', 'T', 'upload', 'ready', 'approved', '1.0.0', %s) RETURNING id",
        (pending,),
    ).fetchone()[0]
    return store, str(lesson)


@pytest.mark.parametrize("state", ["queued", "running"])
def test_a_job_in_either_busy_state_stops_approve_and_discard(
    db: Any, tmp_path: Path, state: str
) -> None:
    store, lesson = _ready(db, tmp_path)
    db.execute(
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
        "VALUES (%s, 'reprocess', %s, '1.2.0', 3)",
        (lesson, state),
    )
    for action in (core.approve, core.discard_pending):
        with pytest.raises(core.Refused, match="not ready"):
            action(db, store, lesson, core.Who("mentor", "iss", "7"))
    assert store.list_keys(".pending") != []


def test_a_removed_lesson_cannot_be_approved_or_discarded(
    db: Any, tmp_path: Path
) -> None:
    store, lesson = _ready(db, tmp_path)
    db.execute("UPDATE video.lesson SET removed_at = now()")
    for action in (core.approve, core.discard_pending):
        with pytest.raises(core.Refused, match="not in this course"):
            action(db, store, lesson, core.Who("mentor", "iss", "7"))


def test_a_discard_is_audited(db: Any, tmp_path: Path) -> None:
    store, lesson = _ready(db, tmp_path)
    core.discard_pending(db, store, lesson, core.Who("mentor", "iss", "7"))
    assert db.execute("SELECT actor, action FROM shared.audit_log").fetchall() == [
        ("mentor", "lesson.discard_pending")
    ]

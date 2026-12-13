"""The lesson insert on PostgreSQL 16. Skipped unless TEST_DATABASE_URL names an EMPTY database."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from video.lessons.create import create_lesson
from video.lessons.names import FormError, lesson_names

URL = os.environ.get("TEST_DATABASE_URL", "")
REPO = Path(__file__).resolve().parents[4]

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


def test_one_lesson_and_one_entry_and_a_duplicate_is_refused(db: Any) -> None:
    def create() -> str:
        return create_lesson(
            db,
            lesson_names("intro", 1, "Basics", 1, "Welcome"),
            course_slug="intro",
            iss="https://moodle.invalid",
            context_id="42",
            user="7",
        )

    lesson = create()
    with pytest.raises(FormError):
        create()
    assert db.execute("SELECT count(*), min(state) FROM video.lesson").fetchone() == (
        1,
        "uploading",
    )
    assert db.execute(
        "SELECT action, object_ids->>'lesson' FROM shared.audit_log"
    ).fetchall() == [("lesson.create", lesson)]

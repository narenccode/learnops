"""The two restore-check queries on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from video.restore_check.cli import _Postgres

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

REPO = Path(__file__).resolve().parents[4]
SCRIPTS = [
    *sorted((REPO / "libs/db_migrate/migrations/shared").glob("*.up.sql")),
    *sorted((REPO / "modules/video/migrations").glob("*.up.sql")),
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
            for script in SCRIPTS:
                connection.execute(script.read_text(encoding="utf-8"))
            yield connection
        finally:
            connection.execute("DROP SCHEMA IF EXISTS video CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS shared CASCADE")


def lesson(db: Any, name: str, state: str, **extra: str) -> None:
    """One lesson with one complete upload, `raw/<name>`; `extra` sets raw_deleted_at or removed_at."""
    columns = ", ".join(
        [
            "course_slug",
            "lesson_id",
            "lti_context_id",
            "iss",
            "title",
            "kind",
            "state",
            *extra,
        ]
    )
    marks = ", ".join(
        [
            "'c'",
            f"'01-a/{name}'",
            "'1'",
            "'https://m.invalid'",
            "'t'",
            "'upload'",
            f"'{state}'",
        ]
        + ["now()"] * len(extra)
    )
    row = db.execute(
        f"INSERT INTO video.lesson ({columns}) VALUES ({marks}) RETURNING id"  # noqa: S608
    ).fetchone()
    db.execute(
        "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, storage_key, state, iss, "
        "lti_context_id) VALUES (%s, %s, 'main', 1, %s, 'complete', 'i', '1')",
        (row[0], name, f"raw/{name}/main.mp4"),
    )


def test_only_what_a_restore_must_bring_back_is_asked_for(db: Any) -> None:
    lesson(db, "wanted", "ready")
    lesson(db, "raw-deleted", "ready", raw_deleted_at="")
    lesson(db, "removed", "ready", removed_at="")
    lesson(db, "unfinished", "queued")
    repository = _Postgres(URL)
    assert repository.raw_keys() == ["raw/unfinished/main.mp4", "raw/wanted/main.mp4"]
    assert repository.ready_folders() == [
        "courses/c/01-a/raw-deleted",
        "courses/c/01-a/wanted",
    ]

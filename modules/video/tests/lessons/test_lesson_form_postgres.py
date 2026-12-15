"""The form's SQL on PostgreSQL 16. Skipped unless TEST_DATABASE_URL names an EMPTY database."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from gateway_session import Principal
from video.lessons.names import FormError, lesson_names
from video.lessons.repository import PostgresLessonForm

URL = os.environ.get("TEST_DATABASE_URL", "")
REPO = Path(__file__).resolve().parents[4]
MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)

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
            for name in ("0001_course_link", "0002_audit_log"):
                script = REPO / f"libs/db_migrate/migrations/shared/{name}.up.sql"
                connection.execute(script.read_text(encoding="utf-8"))
            for script in sorted((REPO / "modules/video/migrations").glob("*.up.sql")):
                connection.execute(script.read_text(encoding="utf-8"))
            yield connection
        finally:
            connection.execute("DROP SCHEMA IF EXISTS video CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS shared CASCADE")


def form() -> PostgresLessonForm:
    import psycopg

    return PostgresLessonForm(lambda: psycopg.connect(URL, autocommit=True))


def link(db: Any, shortname: str | None) -> None:
    db.execute(
        "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id, course_shortname) "
        "VALUES ('https://moodle.invalid', '42', 'site', 42, %s)",
        (shortname,),
    )


def test_the_course_name_comes_from_the_link_of_this_platform_and_course(
    db: Any,
) -> None:
    assert form().course_shortname(MENTOR) is None  # not linked
    link(db, "Intro to Git")
    assert form().course_shortname(MENTOR) == "Intro to Git"
    other = Principal("https://moodle.invalid", "7", "mentor", "43", None)
    assert form().course_shortname(other) is None


def test_a_link_with_no_name_counts_as_none(db: Any) -> None:
    link(db, None)
    assert form().course_shortname(MENTOR) is None


def test_the_lesson_is_created_in_the_sessions_course_and_a_duplicate_is_refused(
    db: Any,
) -> None:
    names = lesson_names("intro", 1, "Basics", 1, "Welcome")
    lesson = form().create(MENTOR, names)
    row = db.execute(
        "SELECT lti_context_id, iss, created_by_sub, state FROM video.lesson WHERE id = %s",
        (lesson,),
    ).fetchone()
    assert row == ("42", "https://moodle.invalid", "7", "uploading")
    with pytest.raises(FormError):
        form().create(MENTOR, names)

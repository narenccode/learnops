"""The retention SQL on PostgreSQL 16. Skipped unless TEST_DATABASE_URL names an EMPTY database."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from media_storage.local import LocalStore
from video.retention import cli, remove
from video.retention.repository import PostgresRepository

URL = os.environ.get("TEST_DATABASE_URL", "")
REPO = Path(__file__).resolve().parents[4]
ENV = {"VIDEO_DATABASE_URL": URL, "VIDEO_LESSON_MAX_AGE_DAYS": "100"}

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


def lesson(db: Any, name: str, ready_days_ago: int) -> str:
    row = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "ready_at) VALUES ('intro', %s, '42', 'https://moodle.invalid', 'T', 'upload', 'ready', "
        "now() - make_interval(days => %s)) RETURNING id",
        (f"01-basics/{name}", ready_days_ago),
    ).fetchone()
    return str(row[0])


def upload(
    db: Any, lesson_id: str, key: str, state: str = "complete", idle_days: int = 0
) -> None:
    db.execute(
        "INSERT INTO video.upload (lesson_id, tus_id, role, size_bytes, storage_key, state, iss, "
        "lti_context_id, uploaded_by_sub, last_activity_at) VALUES (%s, %s, 'main', 1, %s, %s, "
        "'https://moodle.invalid', '42', '7', now() - make_interval(days => %s))",
        (lesson_id, key, key, state, idle_days),
    )


def test_apply_deletes_only_what_is_due_and_restore_brings_a_lesson_back(
    db: Any, tmp_path: Path
) -> None:
    store = LocalStore(tmp_path / "media")
    old, recent, busy = (
        lesson(db, "01-old", 200),
        lesson(db, "02-new", 1),
        lesson(db, "03-busy", 200),
    )
    for key, owner in (
        ("raw/old.mp4", old),
        ("raw/new.mp4", recent),
        ("raw/busy.mp4", busy),
    ):
        store.put_bytes(key, b"x")
        upload(db, owner, key)
    store.put_bytes("raw/gone.mp4", b"x")
    upload(db, recent, "raw/gone.mp4", "in_progress", idle_days=31)
    db.execute(
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, attempts, max_attempts) "
        "VALUES (%s, 'reprocess', 'queued', '1.0.0', 0, 3)",
        (busy,),
    )
    store.put_bytes("courses/intro/01-basics/01-old/lesson.json", b"{}")
    answers = iter(["yes"])

    def run(*args: str) -> int:
        return cli.main(
            list(args), env=ENV, store=store, ask=lambda prompt: next(answers)
        )

    assert run("--check") == 1
    assert run("--apply", "--lessons") == 0
    assert [store.exists(k) for k in ("raw/old.mp4", "raw/new.mp4", "raw/busy.mp4", "raw/gone.mp4")] == [
        False, True, True, False,
    ]  # fmt: skip
    assert db.execute("SELECT count(*) FROM video.upload").fetchone() == (3,)
    assert db.execute(
        "SELECT uploaded_by_sub FROM video.upload WHERE lesson_id = %s", (old,)
    ).fetchone() == (None,)
    assert not store.exists("courses/intro/01-basics/01-old/lesson.json")
    actions = db.execute(
        "SELECT action FROM shared.audit_log ORDER BY action"
    ).fetchall()
    assert actions == [
        ("lesson.remove",),
        ("raw.delete",),
        ("upload.abandoned.delete",),
    ]
    assert run("--check") == 0

    assert run("--restore", "courses/intro/01-basics/01-old") == 0
    assert store.exists("courses/intro/01-basics/01-old/lesson.json")
    assert db.execute(
        "SELECT removed_at FROM video.lesson WHERE id = %s", (old,)
    ).fetchone() == (None,)


def test_remove_then_purge_after_thirty_days(db: Any, tmp_path: Path) -> None:
    store = LocalStore(tmp_path / "media")
    lesson(db, "01-old", 1)
    folder = "courses/intro/01-basics/01-old"
    store.put_bytes(f"{folder}/720p.mp4", b"x")
    run = {"env": ENV, "store": store}
    assert remove.main([folder], ask=lambda prompt: "yes", **run) == 0
    assert cli.main(["--check"], **run) == 0  # removed today: still restorable
    db.execute("UPDATE video.lesson SET removed_at = now() - interval '31 days'")
    assert cli.main(["--check"], **run) == 1
    assert cli.main(["--apply"], **run) == 0
    assert store.list_keys(".trash") == []
    assert cli.main(["--restore", folder], **run) == 2
    assert db.execute(
        "SELECT actor, action FROM shared.audit_log ORDER BY id"
    ).fetchall() == [
        ("system:video-remove", "lesson.remove"),
        ("system:video-retention", "lesson.purge"),
    ]


@pytest.mark.parametrize("mark", ["mark_removed", "mark_raw_deleted"])
def test_a_job_queued_while_retention_waits_is_seen(db: Any, mark: str) -> None:
    import threading

    import psycopg

    lesson_id = lesson(db, "01-old", 200)
    seen: list[bool] = []
    with psycopg.connect(URL, autocommit=True) as other:
        repo = PostgresRepository(other)

        def retention() -> None:
            with repo.transaction():
                seen.append(getattr(repo, mark)(lesson_id))

        thread = threading.Thread(target=retention)
        with db.transaction():  # as the reprocess request does
            db.execute(
                "SELECT id FROM video.lesson WHERE id = %s FOR UPDATE", (lesson_id,)
            )
            thread.start()
            thread.join(timeout=1)  # it is waiting for the row
            db.execute(
                "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
                "VALUES (%s, 'reprocess', 'queued', '1.0.0', 3)",
                (lesson_id,),
            )
        thread.join(timeout=10)
    assert seen == [False]


def test_a_lesson_that_expires_after_the_lookup_is_not_restored(db: Any) -> None:
    lesson_id = lesson(db, "01-old", 200)
    aged = "UPDATE video.lesson SET removed_at = now() - make_interval(days => %s)"
    repo = PostgresRepository(db)
    db.execute(aged, (29,))
    found = repo.removed_lesson("intro", "01-basics/01-old")
    assert found is not None and found.restorable
    db.execute(aged, (31,))
    assert repo.mark_restored(lesson_id) is False

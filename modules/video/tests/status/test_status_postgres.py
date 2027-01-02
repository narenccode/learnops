"""The status SQL on PostgreSQL 16. Skipped unless TEST_DATABASE_URL names an EMPTY database."""

import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from gateway_session import Principal
from video.player.placement import PostgresPlacements
from video.player.progress import (
    MAX_RANGES,
    PostgresProgress,
    Progress,
    TooManyRanges,
)
from video.player.repository import PostgresPlayer
from video.progress.cli import PostgresRepository as ProgressRows
from video.status.repository import PostgresLessons

URL = os.environ.get("TEST_DATABASE_URL", "")
REPO = Path(__file__).resolve().parents[4]
MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)
OTHER = Principal("https://moodle.invalid", "8", "mentor", "43", None)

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


def lessons() -> PostgresLessons:
    import psycopg

    return PostgresLessons(lambda: psycopg.connect(URL, autocommit=True))


def failed_lesson(db: Any) -> str:
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state) "
        "VALUES ('intro', '01-basics/01-welcome', '42', 'https://moodle.invalid', 'Welcome', 'upload', "
        "'failed') RETURNING id"
    ).fetchone()[0]
    job = db.execute(
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, attempts, max_attempts, "
        "error_message) VALUES (%s, 'process', 'failed', '1.0.0', 3, 3, 'No speech. Try again.') "
        "RETURNING id",
        (lesson,),
    ).fetchone()[0]
    db.execute(
        "INSERT INTO video.step (job_id, name, state, attempts, started_at, finished_at, error_message) "
        "VALUES (%s, 'transcribe', 'failed', 3, now(), now(), 'No speech. Try again.')",
        (job,),
    )
    return str(lesson)


def test_the_list_and_detail_show_the_failed_step_to_its_own_course_only(
    db: Any,
) -> None:
    lesson = failed_lesson(db)
    [row] = lessons().list(MENTOR)
    assert (row["state"], row["failed_step"], row["error"]) == (
        "failed",
        "transcribe",
        "No speech. Try again.",
    )
    found = lessons().get(MENTOR, lesson)
    assert found is not None and found["steps"][0]["name"] == "transcribe"
    assert lessons().list(OTHER) == [] and lessons().get(OTHER, lesson) is None


def test_retry_queues_the_job_again_and_records_who_asked(db: Any) -> None:
    lesson = failed_lesson(db)
    assert lessons().retry(OTHER, lesson) is False
    assert lessons().retry(MENTOR, lesson) is True
    assert db.execute(
        "SELECT state, attempts, error_message FROM video.job"
    ).fetchone() == ("queued", 0, None)
    assert db.execute("SELECT state FROM video.lesson").fetchone() == ("queued",)
    assert db.execute(
        "SELECT action, actor, lti_context_id FROM shared.audit_log"
    ).fetchall() == [("job.retry_requested", "7", "42")]
    assert lessons().retry(MENTOR, lesson) is False  # no longer failed


def test_retry_queues_a_failed_reprocess_job_not_the_older_process_job(db: Any) -> None:
    lesson = failed_lesson(db)
    db.execute(
        "UPDATE video.job SET state = 'succeeded', created_at = now() - interval '1 day'"
    )
    again = db.execute(
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, attempts, max_attempts, "
        "error_message) VALUES (%s, 'reprocess', 'failed', '1.1.0', 3, 3, 'No. Try again.') "
        "RETURNING id",
        (lesson,),
    ).fetchone()[0]
    assert lessons().retry(MENTOR, lesson) is True
    assert db.execute(
        "SELECT kind, state, attempts FROM video.job ORDER BY created_at"
    ).fetchall() == [
        ("process", "succeeded", 3),
        ("reprocess", "queued", 0),
    ]
    assert db.execute("SELECT object_ids->>'job' FROM shared.audit_log").fetchall() == [
        (str(again),)
    ]


def test_a_failed_lesson_whose_job_has_not_failed_is_left_as_it_is(db: Any) -> None:
    lesson = failed_lesson(db)
    db.execute("UPDATE video.job SET state = 'succeeded'")
    assert lessons().retry(MENTOR, lesson) is False
    assert db.execute("SELECT state FROM video.lesson").fetchone() == ("failed",)
    assert db.execute("SELECT count(*) FROM shared.audit_log").fetchone() == (0,)


def test_the_detail_has_the_review_state_a_waiting_flag_and_the_folders_chapters(
    db: Any, tmp_path: Path
) -> None:
    import json

    import psycopg

    from media_storage.config import StorageSettings, create_store

    store = create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "m")}
        )
    )
    lesson_id = failed_lesson(db)
    folder = "courses/intro/01-basics/01-welcome"
    store.put_bytes(
        f"{folder}/chapters.json",
        json.dumps([{"start": 0, "end": 4, "title": "Hello"}]).encode(),
    )
    store.put_bytes(
        f".pending/{folder}/chapters.json",
        json.dumps([{"start": 0, "end": 4, "title": "WAITING, not served"}]).encode(),
    )
    db.execute(
        "UPDATE video.lesson SET review_state = 'approved', pending_pipeline_version = '1.1.0'"
    )
    both = PostgresLessons(lambda: psycopg.connect(URL, autocommit=True), store)
    found = both.get(MENTOR, lesson_id)
    assert found is not None
    assert found["review_state"] == "approved" and found["has_pending"] is True
    assert found["chapters"] == [{"start": 0, "end": 4, "title": "Hello"}]
    assert both.get(OTHER, lesson_id) is None
    # Without a store the detail still opens, with empty lists.
    plain = lessons().get(MENTOR, lesson_id)
    assert plain is not None and plain["chapters"] == []


def test_the_detail_gives_the_lesson_folder_and_the_media_address(db: Any) -> None:
    import psycopg

    lesson_id = failed_lesson(db)

    def connect() -> Any:
        return psycopg.connect(URL, autocommit=True)

    found = PostgresLessons(connect, None, "https://media.lab.invalid").get(
        MENTOR, lesson_id
    )
    assert found is not None
    assert found["folder"] == "courses/intro/01-basics/01-welcome"  # relative (C-08)
    assert found["media_base_url"] == "https://media.lab.invalid"
    # No address set: the page is told so by an empty text, and the folder is still given.
    unset = PostgresLessons(connect).get(MENTOR, lesson_id)
    assert unset is not None and unset["media_base_url"] == ""
    assert unset["folder"] == "courses/intro/01-basics/01-welcome"
    # The list does not carry them: only the detail page needs them.
    listed = PostgresLessons(connect, None, "https://media.lab.invalid").list(MENTOR)
    assert all("folder" not in item and "media_base_url" not in item for item in listed)


@pytest.mark.parametrize("error", ["config", "storage", "os"])
def test_a_media_store_that_cannot_be_opened_still_gives_the_database_detail(
    db: Any, error: str
) -> None:
    import psycopg

    from media_storage.base import StorageError
    from media_storage.config import StorageConfigError

    raised = {
        "config": StorageConfigError("MEDIA_STORAGE is wrong"),
        "storage": StorageError("down"),
        "os": PermissionError("/srv/learnops-media"),
    }[error]

    def broken() -> Any:
        raise raised

    lesson_id = failed_lesson(db)
    found = PostgresLessons(lambda: psycopg.connect(URL, autocommit=True), broken).get(
        MENTOR, lesson_id
    )
    assert found is not None and found["title"] == "Welcome"
    assert found["chapters"] == [] and found["slides"] == []
    assert found["captions_preview"] == [] and found["review_state"] == "draft"


def test_a_programming_error_in_the_store_factory_is_not_swallowed(db: Any) -> None:
    import psycopg

    def buggy() -> Any:
        raise KeyError("bug")

    lesson_id = failed_lesson(db)
    with pytest.raises(KeyError):
        PostgresLessons(lambda: psycopg.connect(URL, autocommit=True), buggy).get(
            MENTOR, lesson_id
        )


def test_the_last_bbb_poll_is_the_one_row_the_poller_keeps(db: Any) -> None:
    assert lessons().bbb_last_poll() is None
    db.execute(
        "INSERT INTO video.job (kind, state, max_attempts, finished_at) "
        "VALUES ('bbb_poll', 'succeeded', 1, '2026-12-19T10:30:00+00:00')"
    )
    polled = lessons().bbb_last_poll()
    assert polled is not None and polled.isoformat().startswith("2026-12-19T10:30:00")
    db.execute(  # a failed or running poll row is not "the last successful poll"
        "INSERT INTO video.job (kind, state, max_attempts, finished_at) "
        "VALUES ('bbb_poll', 'failed', 1, '2026-12-20T00:00:00+00:00')"
    )
    assert lessons().bbb_last_poll() == polled


def test_the_player_reads_only_the_sessions_course_and_no_removed_lesson(
    db: Any,
) -> None:
    """FR-X-02, SEC-02."""
    import psycopg

    player = PostgresPlayer(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    row = player.find(MENTOR, lesson)
    assert row is not None
    assert (row.folder, row.state, row.review_state) == (
        "courses/intro/01-basics/01-welcome",
        "failed",
        "draft",
    )
    assert player.find(OTHER, lesson) is None
    db.execute("UPDATE video.lesson SET removed_at = now()")
    assert player.find(MENTOR, lesson) is None


def test_a_placement_keeps_one_lesson_of_its_own_course(db: Any) -> None:
    """FR-X-01, SEC-02."""
    import psycopg

    placements = PostgresPlacements(lambda: psycopg.connect(URL, autocommit=True))
    mentor = replace(MENTOR, resource_link_id="link-1")
    lesson = failed_lesson(db)
    assert placements.get(mentor) is None
    # Only a ready lesson can be saved, however the request is made.
    for state in ("uploading", "queued", "processing", "failed"):
        db.execute("UPDATE video.lesson SET state = %s", (state,))
        assert not placements.set(mentor, lesson)
    assert placements.get(mentor) is None
    db.execute("UPDATE video.lesson SET state = 'ready'")
    assert not placements.set(replace(OTHER, resource_link_id="link-1"), lesson)
    assert placements.set(mentor, lesson) and placements.set(mentor, lesson)
    assert placements.get(mentor) == lesson
    assert placements.get(replace(mentor, resource_link_id="link-2")) is None
    db.execute("UPDATE video.lesson SET removed_at = now()")
    assert placements.get(mentor) is None
    assert not placements.set(mentor, lesson)


def test_progress_is_each_persons_own_and_can_be_removed(db: Any) -> None:
    """FR-X-13, SEC-02."""
    import psycopg

    store = PostgresProgress(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    assert store.read(OTHER, lesson) is None
    assert store.save(OTHER, lesson, Progress()) is None
    assert store.read(MENTOR, lesson) == Progress()
    store.save(MENTOR, lesson, Progress(segments=[(0, 10)], mode="pip"))
    saved = store.save(MENTOR, lesson, Progress(segments=[(5, 20)], position_s=20))
    assert saved == Progress(segments=[(0, 20)], position_s=20, mode="pip")
    assert store.read(MENTOR, lesson) == saved
    rows = ProgressRows(db)
    assert rows.find(None, "nobody", MENTOR.iss).watched == 0
    assert rows.find("courses/intro/01-basics/01-welcome", None, None).watched == 1
    # The same sub at another platform is another person, and stays.
    elsewhere = "https://other-moodle.invalid"
    db.execute(
        "INSERT INTO video.watch (lesson, iss, sub) VALUES (%s, %s, %s)",
        (lesson, elsewhere, MENTOR.sub),
    )
    assert rows.remove(None, MENTOR.sub, MENTOR.iss).watched == 1
    assert store.read(MENTOR, lesson) == Progress()
    assert rows.find(None, MENTOR.sub, elsewhere).watched == 1


def test_a_save_that_would_not_fit_changes_nothing(db: Any) -> None:
    """FR-X-13: watched history is never cut off silently."""
    import psycopg

    store = PostgresProgress(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    full = Progress(segments=[(i * 2, i * 2 + 1) for i in range(MAX_RANGES)])
    store.save(MENTOR, lesson, full)
    with pytest.raises(TooManyRanges):
        store.save(MENTOR, lesson, Progress(segments=[(9000, 9001)], position_s=9001))
    assert store.read(MENTOR, lesson) == full
    # A range that only joins stored ones still fits.
    assert store.save(MENTOR, lesson, Progress(segments=[(1, 2)])) is not None


def test_an_older_save_arriving_late_cannot_move_the_position_back(db: Any) -> None:
    """FR-X-13: the page sends the save as the tab is left while an earlier one may still be on its way."""
    import psycopg

    store = PostgresProgress(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    store.save(
        MENTOR,
        lesson,
        Progress(segments=[(0, 10)], position_s=10, mode="pip", order=200),
    )
    late = store.save(
        MENTOR,
        lesson,
        Progress(segments=[(10, 20)], position_s=20, mode="side", order=100),
    )
    # The ranges are still joined, the position and layout stay those of the newer save.
    assert (
        late.model_dump()
        == Progress(segments=[(0, 20)], position_s=10, mode="pip").model_dump()
    )  # type: ignore[union-attr]
    kept = store.read(MENTOR, lesson)
    assert (
        kept is not None and kept.order == 200
    )  # read back, so the page can count on from it
    assert kept.model_dump() == late.model_dump()  # type: ignore[union-attr]
    newer = store.save(MENTOR, lesson, Progress(position_s=300, mode="side", order=300))
    expected = Progress(segments=[(0, 20)], position_s=300, mode="side")
    assert newer.model_dump() == expected.model_dump()  # type: ignore[union-attr]
    # A save without an order, from a page that sends none, still overwrites, as before.
    assert store.save(MENTOR, lesson, Progress(position_s=5)).position_s == 5  # type: ignore[union-attr]


def test_two_saves_with_the_same_order_leave_the_stored_position_alone(db: Any) -> None:
    """Two tabs can make the same order; neither can be told to be the newer, so the stored one stays."""
    import psycopg

    store = PostgresProgress(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    store.save(MENTOR, lesson, Progress(position_s=10, mode="pip", order=500))
    tied = store.save(
        MENTOR, lesson, Progress(segments=[(1, 2)], position_s=99, order=500)
    )
    expected = Progress(segments=[(1, 2)], position_s=10, mode="pip")
    assert tied.model_dump() == expected.model_dump()  # type: ignore[union-attr]


@pytest.mark.parametrize("first", ["tab-a", "tab-b"])
def test_equal_orders_from_two_tabs_end_the_same_whichever_arrives_first(
    db: Any, first: str
) -> None:
    """FR-X-13: two tabs can read the same count at once; the writer then decides, not arrival."""
    import psycopg

    store = PostgresProgress(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    sends = {
        "tab-a": Progress(segments=[(0, 1)], position_s=10, order=500, writer="tab-a"),
        "tab-b": Progress(segments=[(1, 2)], position_s=20, order=500, writer="tab-b"),
    }
    for name in sorted(sends, key=lambda n: n != first):
        store.save(MENTOR, lesson, sends[name])
    kept = store.read(MENTOR, lesson)
    assert kept is not None
    assert (kept.position_s, kept.segments) == (20, [(0, 2)])


def test_an_answer_is_kept_once_for_each_person_and_cue(db: Any) -> None:
    """FR-X-12, SEC-02: only for an approved checkpoint of this course, only offered options."""
    import json

    import psycopg

    store = PostgresProgress(lambda: psycopg.connect(URL, autocommit=True))
    lesson = failed_lesson(db)
    questions = [{"question": "Q", "correct_answer": "A", "distractors": ["B"]}]
    db.execute(
        "INSERT INTO video.checkpoint (lesson_id, revision, chapter_number, chapter_start, "
        "chapter_end, title, idnumber, questions) "
        "VALUES (%s, 1, 1, 0, 60, 'Loops', 'check-01', %s::jsonb)",
        (lesson, json.dumps(questions)),
    )
    assert store.answer(MENTOR, lesson, "check-01", ["A"]) is None  # not approved
    db.execute(
        "UPDATE video.checkpoint SET state = 'approved', approved_by_sub = '7', "
        "approved_at = now()"
    )
    assert store.answer(OTHER, lesson, "check-01", ["A"]) is None
    assert store.answer(MENTOR, lesson, "check-01", ["C"]) is False
    assert store.answer(MENTOR, lesson, "check-01", ["A", "B"]) is False
    assert store.answer(MENTOR, lesson, "check-01", ["B"]) is True
    assert store.answer(MENTOR, lesson, "check-01", ["A"]) is True
    rows = db.execute("SELECT cue_ref, result FROM video.cue_response").fetchall()
    assert rows == [("check-01", {"chosen": ["A"]})]
    assert store.answered(MENTOR, lesson) == ["check-01"]
    assert store.answered(replace(MENTOR, sub="someone-else"), lesson) == []
    assert store.answered(OTHER, lesson) is None

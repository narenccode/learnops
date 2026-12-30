"""FR-V-14 (part): queueing and running the drafting job (design 15.2, OPS-10) on PostgreSQL 16, with the
fake model and a local store. Skips without TEST_DATABASE_URL."""

import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from media_storage.local import LocalStore
from model_interface.providers import get_provider, reset_provider

from video.checkpoints import jobs, step
from video.checkpoints.jobs import queue_drafting
from video.checkpoints.repository import LessonNotEligible
from video.jobs.store import JobStore

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
REPO = Path(__file__).resolve().parents[4]
FOLDER = "courses/python-101/01-intro/02-variables"
ON = {"FEATURE_CHECKPOINTS": "true"}
WORDS = "PRIVATE-SPOKEN-WORDS"
CHAPTERS = [
    {"start": 0, "end": 60, "title": "Setup"},
    {"start": 60, "end": 120, "title": "Commits"},
]
SEGMENTS = [
    {"start": 5.0, "end": 50.0, "text": f"Install the tool. {WORDS}", "words": []},
    {"start": 65.0, "end": 110.0, "text": "A commit records a snapshot.", "words": []},
]
ANSWER = {
    "questions": [
        {
            "question": "What does a commit record?",
            "correct_answer": "A snapshot",
            "distractors": ["A branch", "A remote"],
            "explanation": "The lecture says so.",
        }
    ]
}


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


def make_lesson(db: Any, *, state: str = "ready", review: str = "approved") -> str:
    return str(
        db.execute(
            "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, "
            "state, review_state, pipeline_version) VALUES ('python-101', '01-intro/02-variables', "
            "'7', 'iss', 'T', 'upload', %s, %s, '1.0.0') RETURNING id",
            (state, review),
        ).fetchone()[0]
    )


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    media = LocalStore(tmp_path / "media")
    media.put_bytes(f"{FOLDER}/chapters.json", json.dumps(CHAPTERS).encode())
    meta = {
        "provider": "fake",
        "model": "m",
        "duration_s": 120.0,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    body = json.dumps({"segments": SEGMENTS, "meta": meta}).encode()
    media.put_bytes(f"{FOLDER}/transcript.en.json", body)
    return media


def answers(chapters: tuple[int, ...] = (1, 2)) -> Any:
    reset_provider()
    fake: Any = get_provider()
    step.task_spec()
    for number in chapters:
        chapter = CHAPTERS[number - 1]
        data = step.model_inputs(
            SEGMENTS,
            start=float(chapter["start"]),
            end=float(chapter["end"]),
            count=3,
            budget=4000,
        )
        fake.add_response(step.TASK, data, ANSWER)
    return fake


def run(db: Any, store: LocalStore, env: dict[str, str] | None = None) -> bool:
    return jobs.run_one(
        db, store, "w1", ON if env is None else env, lambda url: db, log_calls=False
    )


def test_queueing_adds_one_checkpoints_job_and_audits_it(db: Any) -> None:
    lesson = make_lesson(db)
    job = queue_drafting(db, lesson, None, "mentor-1")
    assert db.execute(
        "SELECT kind, state, pipeline_version, max_attempts, created_by_sub FROM video.job"
    ).fetchone() == ("checkpoints", "queued", "checkpoints", 1, "mentor-1")
    audit = db.execute(
        "SELECT action, object_ids FROM shared.audit_log WHERE action = 'checkpoint.queue'"
    ).fetchone()
    assert audit[1] == {"job": job, "lesson": lesson}


def test_a_chapter_is_kept_in_the_job_and_a_bad_chapter_is_refused(db: Any) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, 2, "m")
    assert db.execute("SELECT pipeline_version FROM video.job").fetchone() == (
        "checkpoints:2",
    )
    for bad in (0, 100, -1, True):
        with pytest.raises(ValueError):
            queue_drafting(db, lesson, bad, "m")


@pytest.mark.parametrize(
    ("state", "review"), [("queued", "approved"), ("ready", "draft")]
)
def test_a_lesson_that_is_not_ready_and_approved_cannot_be_queued(
    db: Any, state: str, review: str
) -> None:
    lesson = make_lesson(db, state=state, review=review)
    with pytest.raises(LessonNotEligible):
        queue_drafting(db, lesson, None, "m")
    assert db.execute("SELECT count(*) FROM video.job").fetchone() == (0,)


def test_a_removed_or_unknown_lesson_cannot_be_queued(db: Any) -> None:
    lesson = make_lesson(db)
    db.execute("UPDATE video.lesson SET removed_at = now()")
    with pytest.raises(LessonNotEligible):
        queue_drafting(db, lesson, None, "m")
    with pytest.raises(LessonNotEligible):
        queue_drafting(db, "00000000-0000-0000-0000-000000000000", None, "m")


def test_pressing_the_button_twice_for_the_same_scope_gives_the_same_job(
    db: Any,
) -> None:
    lesson = make_lesson(db)
    first = queue_drafting(db, lesson, None, "m")
    assert queue_drafting(db, lesson, None, "m") == first
    second = queue_drafting(db, lesson, 1, "m")
    assert queue_drafting(db, lesson, 1, "m") == second
    assert db.execute("SELECT count(*) FROM video.job").fetchone() == (2,)


def test_a_chapter_request_is_not_taken_for_a_queued_all_chapters_job(db: Any) -> None:
    lesson = make_lesson(db)
    everything = queue_drafting(db, lesson, None, "m")
    one = queue_drafting(db, lesson, 1, "m")
    assert one != everything
    assert db.execute(
        "SELECT pipeline_version FROM video.job ORDER BY created_at"
    ).fetchall() == [("checkpoints",), ("checkpoints:1",)]


def test_an_all_chapters_request_is_not_taken_for_a_queued_chapter_job(db: Any) -> None:
    lesson = make_lesson(db)
    one = queue_drafting(db, lesson, 2, "m")
    everything = queue_drafting(db, lesson, None, "m")
    assert everything != one
    other = queue_drafting(db, lesson, 1, "m")  # and another chapter is its own job
    assert other not in (one, everything)


def test_a_running_job_of_the_same_scope_is_returned_and_of_another_is_not(
    db: Any,
) -> None:
    lesson = make_lesson(db)
    running = queue_drafting(db, lesson, 1, "m")
    db.execute("UPDATE video.job SET state = 'running', locked_by = 'w'")
    assert queue_drafting(db, lesson, 1, "m") == running
    assert queue_drafting(db, lesson, 2, "m") != running


def test_a_finished_job_does_not_stop_a_new_one(db: Any, store: LocalStore) -> None:
    lesson = make_lesson(db)
    first = queue_drafting(db, lesson, None, "m")
    answers()
    assert run(db, store) is True
    assert queue_drafting(db, lesson, None, "m") != first


def test_the_worker_drafts_every_chapter_and_records_the_job(
    db: Any, store: LocalStore
) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    answers()
    assert run(db, store) is True
    assert db.execute(
        "SELECT chapter_number, state FROM video.checkpoint ORDER BY 1"
    ).fetchall() == [(1, "draft"), (2, "draft")]
    assert db.execute(
        "SELECT state, attempts, locked_by FROM video.job"
    ).fetchone() == ("succeeded", 1, None)
    assert db.execute("SELECT name, state FROM video.step").fetchone() == (
        "checkpoints",
        "succeeded",
    )
    actions = {r[0] for r in db.execute("SELECT action FROM shared.audit_log")}
    assert {"job.claim", "job.succeed", "checkpoint.draft"} <= actions


def test_one_chapter_only_when_the_job_names_it(db: Any, store: LocalStore) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, 2, "m")
    answers((2,))
    assert run(db, store) is True
    assert db.execute("SELECT chapter_number FROM video.checkpoint").fetchall() == [
        (2,)
    ]


def test_nothing_due_means_false(db: Any, store: LocalStore) -> None:
    assert run(db, store) is False


def test_a_process_job_is_never_taken_and_a_checkpoints_job_is_not_taken_by_the_pipeline(
    db: Any, store: LocalStore
) -> None:
    lesson = make_lesson(db)
    db.execute(
        "INSERT INTO video.job (lesson_id, kind, state, pipeline_version, max_attempts) "
        "VALUES (%s, 'process', 'queued', '1.0.0', 3)",
        (lesson,),
    )
    assert run(db, store) is False
    queue_drafting(db, lesson, None, "m")
    assert JobStore(db).claim("w9") is not None  # the pipeline took the process job
    assert JobStore(db).claim("w9") is None  # and not the checkpoints one


def test_a_chapter_that_cannot_be_drafted_fails_the_job_with_numbers_only(
    db: Any, store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    answers((1,))  # chapter 2 gets no answer
    assert run(db, store) is True
    state, error = db.execute("SELECT state, error_message FROM video.job").fetchone()
    assert state == "failed" and "2" in error and WORDS not in error
    assert db.execute("SELECT chapter_number FROM video.checkpoint").fetchall() == [
        (1,)
    ]
    step_row = db.execute("SELECT state, error_message FROM video.step").fetchone()
    assert step_row[0] == "failed" and WORDS not in (step_row[1] or "")


def test_a_lesson_that_stopped_being_approved_fails_the_job_and_drafts_nothing(
    db: Any, store: LocalStore
) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    db.execute("UPDATE video.lesson SET review_state = 'draft'")
    answers()
    assert run(db, store) is True
    assert db.execute("SELECT state FROM video.job").fetchone() == ("failed",)
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone() == (0,)


def test_an_unexpected_error_keeps_only_its_type(
    db: Any, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(f"postgresql://secret {WORDS}")

    monkeypatch.setattr(jobs.drafting, "draft_lesson", boom)
    assert run(db, store) is True
    error = db.execute("SELECT error_message FROM video.job").fetchone()[0]
    assert "RuntimeError" in error and "secret" not in error and WORDS not in error


def test_a_job_the_worker_lost_is_failed_and_the_lesson_is_untouched(db: Any) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    db.execute(
        "UPDATE video.job SET state = 'running', locked_by = 'dead', attempts = 1, "
        "locked_at = now() - interval '2 hours'"
    )
    assert jobs.recover_stale(db, 600) == 1
    assert db.execute("SELECT state, locked_by FROM video.job").fetchone() == (
        "failed",
        None,
    )
    assert db.execute("SELECT state FROM video.lesson").fetchone() == ("ready",)


def test_a_poll_runs_checkpoint_jobs_only_when_the_flag_is_on(
    db: Any, store: LocalStore
) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    answers()
    stop = threading.Event()
    assert jobs.run_due(db, store, "w1", {}, lambda url: db, stop, log_calls=False) == 0
    assert db.execute("SELECT state FROM video.job").fetchone() == ("queued",)
    assert jobs.run_due(db, store, "w1", ON, lambda url: db, stop, log_calls=False) == 1


def lesson_two(db: Any) -> str:
    return str(
        db.execute(
            "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, "
            "state, review_state, pipeline_version) VALUES ('python-101', '01-intro/03-loops', "
            "'7', 'iss', 'T', 'upload', 'ready', 'approved', '1.0.0') RETURNING id"
        ).fetchone()[0]
    )


def test_two_jobs_of_one_lesson_never_run_at_the_same_time(db: Any) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    queue_drafting(db, lesson, 1, "m")
    first = jobs.claim(db, "w1")
    assert first is not None
    assert jobs.claim(db, "w2") is None  # the other scope waits for the first
    jobs._finish(db, first, "w1", None)
    second = jobs.claim(db, "w2")
    assert second is not None and second.id != first.id


def test_jobs_of_different_lessons_run_together(db: Any) -> None:
    queue_drafting(db, make_lesson(db), None, "m")
    queue_drafting(db, lesson_two(db), None, "m")
    one, two = jobs.claim(db, "w1"), jobs.claim(db, "w2")
    assert one is not None and two is not None and one.lesson_id != two.lesson_id


def test_two_workers_asking_at_once_cannot_both_take_a_job_of_one_lesson(
    db: Any,
) -> None:
    import psycopg

    lesson = make_lesson(db)
    for round_ in range(8):
        db.execute("DELETE FROM video.step")
        db.execute("DELETE FROM video.job")
        queue_drafting(db, lesson, None, "m")
        queue_drafting(db, lesson, 1 + round_ % 2, "m")
        barrier = threading.Barrier(2)
        taken: list[Any] = []

        def ask(name: str) -> None:
            with psycopg.connect(URL, autocommit=True) as mine:
                barrier.wait()
                taken.append(jobs.claim(mine, name))

        threads = [threading.Thread(target=ask, args=(w,)) for w in ("wa", "wb")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len([t for t in taken if t is not None]) == 1
        assert db.execute(
            "SELECT count(*) FROM video.job WHERE state = 'running'"
        ).fetchone() == (1,)


def test_a_heartbeat_keeps_the_job_and_says_no_after_the_job_was_lost(db: Any) -> None:
    queue_drafting(db, make_lesson(db), None, "m")
    job = jobs.claim(db, "w1")
    assert job is not None
    db.execute("UPDATE video.job SET locked_at = now() - interval '2 hours'")
    assert jobs.heartbeat(db, job, "w1") is True
    assert db.execute(
        "SELECT locked_at > now() - interval '1 minute' FROM video.job"
    ).fetchone() == (True,)
    assert jobs.heartbeat(db, job, "someone-else") is False
    db.execute("UPDATE video.job SET locked_at = now() - interval '2 hours'")
    assert jobs.recover_stale(db, 600) == 1
    assert jobs.heartbeat(db, job, "w1") is False


def test_a_long_running_job_stays_owned_because_every_chapter_renews_it(
    db: Any, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue_drafting(db, make_lesson(db), None, "m")
    answers()
    real = jobs.heartbeat
    fresh: list[bool] = []

    def spy(database: Any, job: Any, worker: str) -> bool:
        database.execute("UPDATE video.job SET locked_at = now() - interval '2 hours'")
        alive = real(database, job, worker)
        fresh.append(
            database.execute(
                "SELECT locked_at > now() - interval '1 minute' FROM video.job"
            ).fetchone()[0]
        )
        return alive

    monkeypatch.setattr(jobs, "heartbeat", spy)
    assert run(db, store) is True
    assert fresh and all(fresh)
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone() == (2,)


def test_a_worker_that_lost_its_job_cannot_save_a_draft_or_finish_the_job(
    db: Any, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue_drafting(db, make_lesson(db), None, "m")
    answers()
    real = step.draft_questions
    calls: list[int] = []

    def slow(inputs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:  # while the model works, another worker recovers the job
            db.execute("UPDATE video.job SET locked_at = now() - interval '3 hours'")
            assert jobs.recover_stale(db, 600) == 1
        return real(inputs)

    monkeypatch.setattr(step, "draft_questions", slow)
    assert run(db, store) is True
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone() == (0,)
    assert len(calls) == 1  # chapter 2 was not even tried
    state, error = db.execute("SELECT state, error_message FROM video.job").fetchone()
    assert (
        state == "failed" and "stopped" in error
    )  # the recovery's text, not overwritten
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone() == (0,)


def test_a_job_that_was_lost_is_not_saved_over_even_when_the_save_races_the_recovery(
    db: Any,
) -> None:
    lesson = make_lesson(db)
    queue_drafting(db, lesson, None, "m")
    job = jobs.claim(db, "w1")
    assert job is not None
    repository = jobs.JobRepository(db, job.id, "w1")
    record = repository.lesson("python-101", "01-intro/02-variables")
    assert record is not None
    db.execute("UPDATE video.job SET locked_at = now() - interval '3 hours'")
    jobs.recover_stale(db, 600)
    with pytest.raises(jobs.LostJob):
        repository.save_draft(
            record,
            revision=1,
            chapter=1,
            start=0.0,
            end=60.0,
            title="Setup",
            idnumber="cp-01-02-r1-01",
            questions=[ANSWER["questions"][0]],
        )
    assert db.execute("SELECT count(*) FROM video.checkpoint").fetchone() == (0,)

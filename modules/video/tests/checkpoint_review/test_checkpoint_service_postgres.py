"""FR-V-14 (part): the checkpoint service and the stale rule on PostgreSQL 16. Skips without TEST_DATABASE_URL."""

import json
import os
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from contracts import check_within_duration, validate_cues
from gateway_session import Principal
from media_storage.local import LocalStore

from video.approval import core as approval
from video.checkpoints.service import PostgresCheckpoints
from video.review.routes import Refusal

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
REPO = Path(__file__).resolve().parents[4]
ISS, CONTEXT = "https://moodle.invalid", "42"
MENTOR = Principal(ISS, "mentor-1", "mentor", CONTEXT, None)
OTHER_COURSE = Principal(ISS, "mentor-2", "mentor", "99", None)
FOLDER = "courses/python-101/01-intro/02-variables"
QUESTION = {
    "question": "What does a commit record?",
    "correct_answer": "A snapshot",
    "distractors": ["A branch", "A remote"],
    "explanation": "",
}
WORDS = "PRIVATE-SPOKEN-WORDS"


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


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    made = LocalStore(tmp_path / "media")
    made.put_bytes(f"{FOLDER}/lesson.json", json.dumps({"duration_s": 120.0}).encode())
    chapters = [
        {"start": 0, "end": 60, "title": "Setup"},
        {"start": 60, "end": 120, "title": "Commits"},
    ]
    made.put_bytes(f"{FOLDER}/chapters.json", json.dumps(chapters).encode())
    made.put_bytes(f"{FOLDER}/cues.json", b"[]")
    return made


def service(db: Any, store: LocalStore) -> PostgresCheckpoints:
    return PostgresCheckpoints(lambda: nullcontext(db), store)


def make(db: Any, *, review: str = "approved", rows: int = 2) -> str:
    lesson = db.execute(
        "INSERT INTO video.lesson (course_slug, lesson_id, lti_context_id, iss, title, kind, state, "
        "review_state, pipeline_version) VALUES ('python-101', '01-intro/02-variables', %s, %s, "
        "'T', 'upload', 'ready', %s, '1.0.0') RETURNING id",
        (CONTEXT, ISS, review),
    ).fetchone()[0]
    for number in range(1, rows + 1):
        db.execute(
            "INSERT INTO video.checkpoint (lesson_id, revision, chapter_number, chapter_start, "
            "chapter_end, title, idnumber, questions) VALUES (%s, 1, %s, %s, %s, %s, %s, %s::jsonb)",
            (
                lesson,
                number,
                (number - 1) * 60.0,
                number * 60.0,
                f"Old title {number}",
                f"cp-01-02-r1-{number:02d}",
                json.dumps([QUESTION]),
            ),
        )
    return str(lesson)


def cue_file(store: LocalStore) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = json.loads(store.read_bytes(f"{FOLDER}/cues.json"))
    assert validate_cues(cues).ok
    assert check_within_duration(120.0, cues=cues).ok
    return cues


def states(db: Any) -> dict[int, str]:
    return dict(
        db.execute("SELECT chapter_number, state FROM video.checkpoint").fetchall()
    )


def test_the_cards_show_each_chapter_with_its_state_and_questions(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    shown = service(db, store).cards(MENTOR, lesson)
    assert [c["chapter"] for c in shown["checkpoints"]] == [1, 2]
    assert shown["checkpoints"][0]["state"] == "draft"
    assert shown["checkpoints"][0]["questions"] == [QUESTION]
    assert shown["download"] is False


def test_a_draft_is_never_in_cues_json(db: Any, store: LocalStore) -> None:
    lesson = make(db)
    service(db, store).edit(MENTOR, lesson, 1, [QUESTION])
    assert cue_file(store) == []


def test_approving_one_chapter_writes_only_its_cue_with_the_current_title(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    assert service(db, store).approve(MENTOR, lesson, 2) == {"approved": [2]}
    assert states(db) == {1: "draft", 2: "approved"}
    [cue] = cue_file(store)
    assert cue == {
        "t": 120.0,
        "type": "h5p",
        "ref": "cp-01-02-r1-02",
        "label": "Check: Commits",
        "required": False,
    }
    who = db.execute(
        "SELECT approved_by_sub FROM video.checkpoint WHERE chapter_number = 2"
    ).fetchone()
    assert who == ("mentor-1",)


def test_approving_all_drafts_writes_every_cue_in_time_order(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    assert service(db, store).approve(MENTOR, lesson, None) == {"approved": [1, 2]}
    assert [c["ref"] for c in cue_file(store)] == ["cp-01-02-r1-01", "cp-01-02-r1-02"]
    assert service(db, store).cards(MENTOR, lesson)["download"] is True


def test_approving_twice_changes_nothing_the_second_time(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, 1)
    first = db.execute(
        "SELECT approved_at FROM video.checkpoint WHERE chapter_number = 1"
    ).fetchone()
    before = store.read_bytes(f"{FOLDER}/cues.json")
    assert service(db, store).approve(MENTOR, lesson, 1) == {"approved": []}
    assert service(db, store).approve(MENTOR, lesson, None) == {"approved": [2]}
    assert (
        db.execute(
            "SELECT approved_at FROM video.checkpoint WHERE chapter_number = 1"
        ).fetchone()
        == first
    )
    assert json.loads(before)[0] == cue_file(store)[0]


def test_editing_an_approved_chapter_makes_it_a_draft_and_takes_its_cue_away(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, None)
    changed = dict(QUESTION, question="A better question?")
    assert service(db, store).edit(MENTOR, lesson, 1, [changed]) == {
        "chapter": 1,
        "state": "draft",
    }
    assert states(db) == {1: "draft", 2: "approved"}
    assert [c["ref"] for c in cue_file(store)] == ["cp-01-02-r1-02"]
    assert db.execute(
        "SELECT approved_by_sub FROM video.checkpoint WHERE chapter_number = 1"
    ).fetchone() == (None,)


def test_dropping_every_question_makes_the_chapter_dropped_and_it_cannot_be_approved(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    assert service(db, store).edit(MENTOR, lesson, 1, []) == {
        "chapter": 1,
        "state": "dropped",
    }
    with pytest.raises(Refusal) as caught:
        service(db, store).approve(MENTOR, lesson, 1)
    assert caught.value.status == 409
    assert service(db, store).approve(MENTOR, lesson, None) == {"approved": [2]}
    assert [c["ref"] for c in cue_file(store)] == ["cp-01-02-r1-02"]


def test_a_stale_chapter_cannot_be_edited_or_approved(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    db.execute("UPDATE video.checkpoint SET state = 'stale'")
    for action in (
        lambda: service(db, store).edit(MENTOR, lesson, 1, [QUESTION]),
        lambda: service(db, store).approve(MENTOR, lesson, 1),
        lambda: service(db, store).approve(MENTOR, lesson, None),
    ):
        with pytest.raises(Refusal) as caught:
            action()
        assert caught.value.status == 409
    assert set(states(db).values()) == {"stale"}
    assert (
        service(db, store).cards(MENTOR, lesson)["checkpoints"][0]["state"] == "stale"
    )


def test_a_chapter_with_no_row_is_404(db: Any, store: LocalStore) -> None:
    lesson = make(db)
    with pytest.raises(Refusal) as caught:
        service(db, store).edit(MENTOR, lesson, 9, [QUESTION])
    assert caught.value.status == 404


def test_a_mentor_of_another_course_gets_not_found_and_changes_nothing(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    for action in (
        lambda: service(db, store).cards(OTHER_COURSE, lesson),
        lambda: service(db, store).edit(OTHER_COURSE, lesson, 1, [QUESTION]),
        lambda: service(db, store).approve(OTHER_COURSE, lesson, None),
    ):
        with pytest.raises(Refusal) as caught:
            action()
        assert caught.value.status == 404
    assert set(states(db).values()) == {"draft"} and cue_file(store) == []


def test_a_lesson_that_is_not_approved_cannot_have_its_questions_approved(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db, review="draft")
    with pytest.raises(Refusal) as caught:
        service(db, store).approve(MENTOR, lesson, None)
    assert caught.value.status == 409 and set(states(db).values()) == {"draft"}


def test_a_cue_that_cannot_be_valid_rolls_the_approval_back(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    db.execute("UPDATE video.checkpoint SET chapter_end = 500 WHERE chapter_number = 2")
    with pytest.raises(Refusal) as caught:
        service(db, store).approve(MENTOR, lesson, 2)
    assert caught.value.status == 409 and "no cue was written" in str(caught.value)
    assert states(db) == {1: "draft", 2: "draft"} or states(db)[2] == "draft"
    assert cue_file(store) == []


def test_a_bad_question_is_refused_before_anything_changes(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    bad = dict(QUESTION, explanation="See https://x.invalid")
    with pytest.raises(Refusal) as caught:
        service(db, store).edit(MENTOR, lesson, 1, [bad])
    assert caught.value.status == 422
    stored = db.execute(
        "SELECT questions FROM video.checkpoint WHERE chapter_number = 1"
    ).fetchone()[0]
    assert stored == [QUESTION]


def test_every_approve_and_edit_is_audited_without_lesson_text(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    changed = dict(QUESTION, question=f"{WORDS}?")
    service(db, store).edit(MENTOR, lesson, 1, [changed])
    service(db, store).approve(MENTOR, lesson, None)
    entries = db.execute(
        "SELECT action, actor, object_ids::text FROM shared.audit_log ORDER BY id"
    ).fetchall()
    assert [e[0] for e in entries] == [
        "checkpoint.edit",
        "checkpoint.approve",
        "checkpoint.approve",
    ]
    assert {e[1] for e in entries} == {"mentor-1"}
    assert all(WORDS not in e[2] and "Setup" not in e[2] for e in entries)


def test_approving_a_re_processed_version_makes_the_questions_stale(
    db: Any, store: LocalStore, tmp_path: Path
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, None)
    db.execute("UPDATE video.lesson SET pending_pipeline_version = '1.1.0'")
    store.put_bytes(f".pending/{FOLDER}/lesson.json", b"{}")
    store.put_bytes(f".pending/{FOLDER}/cues.json", b"[]")
    approval.approve(db, store, lesson, approval.Who("mentor-1", ISS, CONTEXT))
    assert set(states(db).values()) == {"stale"}
    assert store.read_bytes(f"{FOLDER}/cues.json") == b"[]"
    shown = service(db, store).cards(MENTOR, lesson)
    assert {c["state"] for c in shown["checkpoints"]} == {"stale"}
    assert shown["download"] is False


def test_approving_a_first_run_leaves_the_questions_as_they_are(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db, review="draft")
    store.put_bytes(f"{FOLDER}/lesson.json", json.dumps({"duration_s": 120.0}).encode())
    approval.approve(db, store, lesson, approval.Who("mentor-1", ISS, CONTEXT))
    assert set(states(db).values()) == {"draft"}


class CommitFails:
    """A connection whose transaction does its work, then fails when it commits: the database rolls
    back, which is what a lost connection or a full disk at COMMIT does (review of #687)."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        return self._db.execute(*args, **kwargs)

    def transaction(self) -> Any:
        inner = self._db.transaction()

        class Failing:
            def __enter__(self) -> Any:
                return inner.__enter__()

            def __exit__(self, kind: Any, error: Any, trace: Any) -> Any:
                if kind is not None:
                    return inner.__exit__(kind, error, trace)
                failure = RuntimeError("commit failed")
                inner.__exit__(RuntimeError, failure, None)  # rolls the work back
                raise failure

        return Failing()


def test_a_commit_that_fails_after_the_file_was_written_puts_the_old_cues_back(
    db: Any, store: LocalStore
) -> None:
    make(db)
    before = store.read_bytes(f"{FOLDER}/cues.json")
    broken = PostgresCheckpoints(lambda: nullcontext(CommitFails(db)), store)
    with pytest.raises(RuntimeError):
        broken.approve(
            MENTOR, str(db.execute("SELECT id FROM video.lesson").fetchone()[0]), None
        )
    assert states(db) == {1: "draft", 2: "draft"}
    assert store.read_bytes(f"{FOLDER}/cues.json") == before


def test_a_commit_that_fails_after_an_edit_keeps_the_approved_cue_in_the_file(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, 1)
    before = store.read_bytes(f"{FOLDER}/cues.json")
    assert len(cue_file(store)) == 1
    broken = PostgresCheckpoints(lambda: nullcontext(CommitFails(db)), store)
    with pytest.raises(RuntimeError):
        broken.edit(MENTOR, lesson, 1, [{**QUESTION, "question": "A new question?"}])
    assert states(db)[1] == "approved"
    assert store.read_bytes(f"{FOLDER}/cues.json") == before


def test_after_a_failed_commit_the_next_approval_works_and_the_file_matches_the_database(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    broken = PostgresCheckpoints(lambda: nullcontext(CommitFails(db)), store)
    with pytest.raises(RuntimeError):
        broken.approve(MENTOR, lesson, 2)
    service(db, store).approve(MENTOR, lesson, 1)
    assert [c["ref"] for c in cue_file(store)] == ["cp-01-02-r1-01"]
    assert states(db) == {1: "approved", 2: "draft"}


def test_if_the_old_file_cannot_be_put_back_the_next_change_rewrites_it_from_the_database(
    db: Any, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = make(db)
    broken = PostgresCheckpoints(lambda: nullcontext(CommitFails(db)), store)
    real = store.put_bytes
    writes: list[int] = []

    def put(key: str, data: bytes) -> None:
        writes.append(1)
        if len(writes) == 2:  # the put-back after the failed commit
            raise OSError("disk full")
        real(key, data)

    monkeypatch.setattr(store, "put_bytes", put)
    with pytest.raises(RuntimeError):  # the commit error, not the put-back error
        broken.approve(MENTOR, lesson, None)
    assert states(db) == {1: "draft", 2: "draft"}
    monkeypatch.setattr(store, "put_bytes", real)
    service(db, store).approve(MENTOR, lesson, 1)
    assert [c["ref"] for c in cue_file(store)] == ["cp-01-02-r1-01"]


def test_a_failed_put_back_is_reconciled_by_the_next_edit_of_a_draft_row(
    db: Any, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, 1)
    broken = PostgresCheckpoints(lambda: nullcontext(CommitFails(db)), store)
    real = store.put_bytes
    writes: list[int] = []

    def put(key: str, data: bytes) -> None:
        writes.append(1)
        if len(writes) == 2:  # the put-back after the failed commit
            raise OSError("disk full")
        real(key, data)

    monkeypatch.setattr(store, "put_bytes", put)
    with pytest.raises(RuntimeError):
        broken.approve(MENTOR, lesson, 2)
    monkeypatch.setattr(store, "put_bytes", real)
    # The file now names chapter 2, which was never approved.
    assert [c["ref"] for c in json.loads(store.read_bytes(f"{FOLDER}/cues.json"))] == [
        "cp-01-02-r1-01",
        "cp-01-02-r1-02",
    ]
    service(db, store).edit(MENTOR, lesson, 2, [{**QUESTION, "question": "Another?"}])
    assert states(db) == {1: "approved", 2: "draft"}
    assert [c["ref"] for c in cue_file(store)] == ["cp-01-02-r1-01"]


def test_an_edit_that_drops_a_draft_row_also_reconciles_the_file(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    store.put_bytes(f"{FOLDER}/cues.json", b'[{"stale": "cue"}]')
    service(db, store).edit(MENTOR, lesson, 1, [])
    assert states(db)[1] == "dropped"
    assert store.read_bytes(f"{FOLDER}/cues.json") == b"[]"


def _zip_names(data: bytes) -> list[str]:
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return sorted(archive.namelist())


def test_the_download_holds_only_approved_chapters_and_the_fragment(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, 1)
    names = _zip_names(service(db, store).download(MENTOR, lesson))
    assert len([n for n in names if n.endswith(".h5p")]) == 1
    assert any(n.endswith(".yaml") for n in names)
    # The files are named by the activity's idnumber, which ends in the chapter number.
    assert [n for n in names if n.endswith(".h5p")][0].endswith("-01.h5p")


def test_the_download_uses_the_chapter_title_as_it_is_now(
    db: Any, store: LocalStore
) -> None:
    import io
    import zipfile

    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, 1)
    data = service(db, store).download(MENTOR, lesson)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        fragment = next(n for n in archive.namelist() if n.endswith(".yaml"))
        text = archive.read(fragment).decode("utf-8")
    assert "Check: Setup" in text and "Old title" not in text


def test_the_same_approved_chapters_give_the_same_zip(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, None)
    first = service(db, store).download(MENTOR, lesson)
    assert service(db, store).download(MENTOR, lesson) == first


def test_the_download_is_refused_when_nothing_is_approved(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    with pytest.raises(Refusal) as refused:
        service(db, store).download(MENTOR, lesson)
    assert refused.value.status == 409 and refused.value.code == "nothing_approved"
    assert WORDS not in str(refused.value)


def test_a_stale_or_edited_chapter_leaves_the_download(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, None)
    service(db, store).edit(MENTOR, lesson, 1, [{**QUESTION, "question": "New?"}])
    names = _zip_names(service(db, store).download(MENTOR, lesson))
    assert len([n for n in names if n.endswith(".h5p")]) == 1  # chapter 2 only
    service(db, store).edit(MENTOR, lesson, 2, [])
    with pytest.raises(Refusal):
        service(db, store).download(MENTOR, lesson)


def test_another_courses_mentor_cannot_download(db: Any, store: LocalStore) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, 1)
    with pytest.raises(Refusal) as refused:
        service(db, store).download(OTHER_COURSE, lesson)
    assert refused.value.status == 404


def test_the_download_is_refused_for_a_lesson_that_is_no_longer_approved(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, None)
    db.execute(
        "UPDATE video.lesson SET review_state = 'draft' WHERE id = %s", (lesson,)
    )
    with pytest.raises(Refusal) as refused:
        service(db, store).download(MENTOR, lesson)
    assert refused.value.status == 409 and refused.value.code == "not_approved"
    db.execute(
        "UPDATE video.lesson SET review_state = 'approved', removed_at = now() WHERE id = %s",
        (lesson,),
    )
    with pytest.raises(Refusal) as removed:
        service(db, store).download(MENTOR, lesson)
    assert removed.value.status in (404, 409)


def test_a_download_waits_for_a_change_in_progress_and_then_sees_it(
    db: Any, store: LocalStore
) -> None:
    """The approval is taken back in an open transaction: the download must wait for it and then refuse,
    not read the old rows (the boundary of a concurrent state change)."""
    import threading
    import time

    import psycopg

    lesson = make(db)
    service(db, store).approve(MENTOR, lesson, None)
    result: dict[str, Any] = {}

    def download() -> None:
        reader = PostgresCheckpoints(lambda: psycopg.connect(URL), store)
        try:
            result["data"] = reader.download(MENTOR, lesson)
        except Refusal as refusal:
            result["refused"] = refusal

    with psycopg.connect(URL) as other:
        other.execute(
            "UPDATE video.lesson SET review_state = 'draft' WHERE id = %s", (lesson,)
        )
        worker = threading.Thread(target=download)
        worker.start()
        time.sleep(1.0)
        assert worker.is_alive() and result == {}  # waiting on the lesson's lock
        other.commit()
    worker.join(timeout=10)
    assert "data" not in result
    assert result["refused"].status == 409 and result["refused"].code == "not_approved"


def test_draft_queues_one_job_and_pressing_twice_returns_the_same(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    first = service(db, store).draft(MENTOR, lesson, None)
    second = service(db, store).draft(MENTOR, lesson, None)
    assert first["queued"] is True and first["job"] == second["job"]
    jobs = db.execute(
        "SELECT kind, state, pipeline_version, created_by_sub FROM video.job WHERE lesson_id = %s",
        (lesson,),
    ).fetchall()
    assert jobs == [("checkpoints", "queued", "checkpoints", "mentor-1")]


def test_draft_of_one_chapter_is_its_own_job(db: Any, store: LocalStore) -> None:
    lesson = make(db)
    every = service(db, store).draft(MENTOR, lesson, None)
    one = service(db, store).draft(MENTOR, lesson, 2)
    assert one["job"] != every["job"]
    versions = db.execute(
        "SELECT pipeline_version FROM video.job WHERE lesson_id = %s ORDER BY created_at",
        (lesson,),
    ).fetchall()
    assert [v[0] for v in versions] == ["checkpoints", "checkpoints:2"]


def test_draft_for_a_lesson_that_is_not_approved_is_refused_and_queues_nothing(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db, review="draft")
    with pytest.raises(Refusal) as refused:
        service(db, store).draft(MENTOR, lesson, None)
    assert refused.value.status == 409
    assert db.execute("SELECT count(*) FROM video.job").fetchone()[0] == 0


def test_draft_for_a_lesson_of_another_course_is_not_found(
    db: Any, store: LocalStore
) -> None:
    lesson = make(db)
    with pytest.raises(Refusal) as refused:
        service(db, store).draft(OTHER_COURSE, lesson, None)
    assert refused.value.status == 404
    assert db.execute("SELECT count(*) FROM video.job").fetchone()[0] == 0

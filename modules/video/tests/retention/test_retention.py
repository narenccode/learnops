"""FR-V-15: what retention deletes, moves and restores. A local store and a fake repository."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from media_storage.local import LocalStore
from video.retention import cli, messages
from video.retention.repository import Lesson, RawFiles, Upload

FOLDER = "courses/intro/01-basics/01-welcome"
TRASHED = f".trash/removed/{FOLDER}"
RAW = "raw/lesson-1/main.mp4"
LESSON = Lesson(
    "lesson-1", "intro", "01-basics/01-welcome", "https://moodle.invalid", "42"
)
ENV = {"VIDEO_DATABASE_URL": "postgresql://db.invalid/x"}


class FakeRepository:
    def __init__(self) -> None:
        self.raw: list[RawFiles] = []
        self.stale: list[Upload] = []
        self.old: list[Lesson] = []
        self.removed: list[Lesson] = []
        self.live: list[Lesson] = []
        self.expired: list[Lesson] = []
        self.busy = False
        self.changes: list[tuple[str, str]] = []
        self.audit: list[tuple[str, dict[str, Any]]] = []
        self.asked: dict[str, int] = {}
        self.commit_error = False
        self.still_due = True
        self.closed = False

    def due_raw(self, days: int) -> list[RawFiles]:
        self.asked["raw"] = days
        return self.raw

    def stale_uploads(self) -> list[Upload]:
        return self.stale

    def old_lessons(self, days: int) -> list[Lesson]:
        self.asked["lessons"] = days
        return self.old

    def removed_lesson(self, course_slug: str, lesson_id: str) -> Lesson | None:
        wanted = (course_slug, lesson_id)
        return next(
            (x for x in self.removed if (x.course_slug, x.lesson_id) == wanted), None
        )

    def lesson(self, course_slug: str, lesson_id: str) -> Lesson | None:
        wanted = (course_slug, lesson_id)
        return next(
            (x for x in self.live if (x.course_slug, x.lesson_id) == wanted), None
        )

    def is_busy(self, lesson: str) -> bool:
        return self.busy

    def expired_lessons(self) -> list[Lesson]:
        return self.expired

    def claim_expired(self, lesson: str) -> bool:
        return self._mark("purged", lesson)

    def _mark(self, what: str, key: str) -> bool:
        if self.still_due:
            self.changes.append((what, key))
        return self.still_due

    def mark_raw_deleted(self, lesson: str) -> bool:
        return self._mark("raw", lesson)

    def delete_upload(self, upload: str) -> bool:
        return self._mark("upload", upload)

    def mark_removed(self, lesson: str) -> bool:
        return self._mark("removed", lesson)

    def mark_restored(self, lesson: str) -> bool:
        return self._mark("restored", lesson)

    def record(
        self, action: str, iss: str, context_id: str, ids: dict[str, Any]
    ) -> None:
        self.audit.append((action, ids))

    @contextmanager
    def transaction(self) -> Iterator[None]:
        before = (list(self.changes), list(self.audit))
        try:
            yield
            if self.commit_error:
                raise RuntimeError("s3cretvalue")
        except BaseException:
            self.changes, self.audit = before
            raise

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    made = LocalStore(tmp_path / "media")
    made.put_bytes(RAW, b"raw")
    made.put_bytes(f"{FOLDER}/lesson.json", b"{}")
    made.put_bytes(f"{FOLDER}/720p.mp4", b"video")
    return made


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


def run(
    store: LocalStore, repo: FakeRepository, *args: str, env: dict[str, str] | None = None,
    answer: str = "yes",
) -> int:  # fmt: skip
    return cli.main(
        list(args), env={**ENV, **(env or {})}, store=store,
        connect=lambda url: repo, ask=lambda prompt: answer,
    )  # fmt: skip


def due(repo: FakeRepository) -> None:
    repo.raw = [RawFiles(LESSON, (RAW,))]


@pytest.mark.parametrize("args", [[], ["--dry-run"], ["--apply", "--dry-run"]])
def test_without_apply_nothing_changes(
    store: LocalStore,
    repo: FakeRepository,
    args: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    due(repo)
    assert run(store, repo, *args) == 0
    assert store.exists(RAW) and repo.changes == [] and repo.closed
    assert FOLDER in capsys.readouterr().out


def test_check_is_1_when_something_is_due_and_0_otherwise(
    store: LocalStore, repo: FakeRepository
) -> None:
    assert run(store, repo, "--check") == 0
    due(repo)
    assert run(store, repo, "--check") == 1
    assert store.exists(RAW) and repo.changes == []


def test_apply_deletes_due_raw_files_and_records_it(
    store: LocalStore, repo: FakeRepository
) -> None:
    due(repo)
    assert run(store, repo, "--apply", env={"RETENTION_RAW_DAYS": "7"}) == 0
    assert not store.exists(RAW) and store.exists(f"{FOLDER}/720p.mp4")
    assert repo.asked["raw"] == 7 and repo.changes == [("raw", "lesson-1")]
    assert repo.audit == [("raw.delete", {"lesson": "lesson-1", "files": 1})]


def test_apply_removes_an_abandoned_upload(
    store: LocalStore, repo: FakeRepository
) -> None:
    repo.stale = [Upload("upload-1", "lesson-1", RAW, "https://moodle.invalid", "42")]
    assert run(store, repo, "--apply") == 0
    assert not store.exists(RAW) and repo.changes == [("upload", "upload-1")]
    assert repo.audit == [
        ("upload.abandoned.delete", {"lesson": "lesson-1", "upload": "upload-1"})
    ]


def test_a_file_in_a_published_folder_is_never_deleted(
    store: LocalStore, repo: FakeRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.raw = [RawFiles(LESSON, (RAW, f"{FOLDER}/720p.mp4"))]
    repo.stale = [Upload("upload-1", "lesson-1", f"{FOLDER}/lesson.json", "i", "1")]
    assert run(store, repo, "--apply") == 2
    assert store.exists(RAW) and store.exists(f"{FOLDER}/720p.mp4")
    assert store.exists(f"{FOLDER}/lesson.json") and repo.changes == []
    assert "published" in capsys.readouterr().err


def test_a_lesson_no_longer_due_is_left_alone(
    store: LocalStore, repo: FakeRepository
) -> None:
    due(repo)
    repo.still_due = False
    assert run(store, repo, "--apply") == 0
    assert store.exists(RAW) and repo.audit == []


def test_lessons_are_not_removed_without_the_option_or_the_age(
    store: LocalStore, repo: FakeRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.old = [LESSON]
    assert run(store, repo, "--apply", env={"VIDEO_LESSON_MAX_AGE_DAYS": "1"}) == 0
    assert run(store, repo, "--apply", "--lessons") == 2
    assert store.exists(f"{FOLDER}/lesson.json") and repo.changes == []
    assert "VIDEO_LESSON_MAX_AGE_DAYS" in capsys.readouterr().err


@pytest.mark.parametrize("answer", ["", "no", "y"])
def test_removing_lessons_needs_a_typed_yes(
    store: LocalStore, repo: FakeRepository, answer: str
) -> None:
    repo.old = [LESSON]
    env = {"VIDEO_LESSON_MAX_AGE_DAYS": "365"}
    assert run(store, repo, "--apply", "--lessons", env=env, answer=answer) == 2
    assert store.exists(f"{FOLDER}/lesson.json") and repo.changes == []


def test_remove_then_restore_brings_the_lesson_back(
    store: LocalStore, repo: FakeRepository
) -> None:
    repo.old = [LESSON]
    env = {"VIDEO_LESSON_MAX_AGE_DAYS": "365"}
    assert run(store, repo, "--apply", "--lessons", env=env) == 0
    assert store.list_keys(FOLDER) == [] and store.exists(f"{TRASHED}/720p.mp4")
    assert repo.asked["lessons"] == 365 and ("removed", "lesson-1") in repo.changes

    repo.removed = [LESSON]
    assert run(store, repo, "--restore", FOLDER) == 0
    assert store.exists(f"{FOLDER}/720p.mp4") and store.list_keys(TRASHED) == []
    assert [action for action, _ in repo.audit] == ["lesson.remove", "lesson.restore"]


def test_a_failed_commit_puts_the_lesson_folder_back(
    store: LocalStore, repo: FakeRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.old, repo.commit_error = [LESSON], True
    env = {"VIDEO_LESSON_MAX_AGE_DAYS": "365"}
    assert run(store, repo, "--apply", "--lessons", env=env) == 2
    assert store.exists(f"{FOLDER}/lesson.json") and store.list_keys(TRASHED) == []
    assert repo.audit == [] and "s3cretvalue" not in capsys.readouterr().err


@pytest.mark.parametrize("name", [FOLDER, "intro", "../x", "courses/intro"])
def test_restore_refuses_what_was_not_removed(
    store: LocalStore, repo: FakeRepository, name: str
) -> None:
    assert run(store, repo, "--restore", name) == 2
    assert repo.changes == []


@pytest.mark.parametrize(
    "env",
    [
        {"VIDEO_DATABASE_URL": ""},
        {"RETENTION_RAW_DAYS": "0"},
        {"RETENTION_RAW_DAYS": "x"},
        {"VIDEO_LESSON_MAX_AGE_DAYS": "-1"},
    ],
)
def test_a_missing_or_bad_setting_stops_before_anything(
    store: LocalStore, repo: FakeRepository, env: dict[str, str]
) -> None:
    due(repo)
    assert run(store, repo, "--apply", env=env) == 2
    assert store.exists(RAW) and repo.changes == []


def test_the_config_file_can_make_a_run_dry_and_the_command_line_wins(
    store: LocalStore, repo: FakeRepository, tmp_path: Path
) -> None:
    due(repo)
    config = tmp_path / "c.yaml"
    config.write_text("dry-run: true\n", encoding="utf-8")
    assert run(store, repo, "--apply", "--config", str(config)) == 0
    assert store.exists(RAW)
    config.write_text("dry-run: true\ndry-run: false\n", encoding="utf-8")
    assert run(store, repo, "--apply", "--config", str(config)) == 2
    assert store.exists(RAW)


def test_an_unexpected_error_shows_only_its_type(
    store: LocalStore, repo: FakeRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(url: str) -> Any:
        raise RuntimeError(url)

    env = {"VIDEO_DATABASE_URL": "postgresql://s3cretvalue@db.invalid/x"}
    assert cli.main(["--check"], env=env, store=store, connect=refuse) == 2
    err = capsys.readouterr().err
    assert "s3cretvalue" not in err and "RuntimeError" in err
    assert messages.UNEXPECTED.split("{")[0] in err


def all_keys(store: LocalStore) -> list[str]:
    return sorted(store.list_keys())


@pytest.mark.parametrize("what", ["raw", "upload", "purge"])
def test_a_failed_commit_deletes_nothing(
    store: LocalStore, repo: FakeRepository, what: str
) -> None:
    if what == "raw":
        due(repo)
    elif what == "upload":
        repo.stale = [
            Upload("upload-1", "lesson-1", RAW, "https://moodle.invalid", "42")
        ]
    else:
        store.put_bytes(f"{TRASHED}/720p.mp4", b"gone")
        repo.expired = [LESSON]
    before = all_keys(store)
    repo.commit_error = True
    assert run(store, repo, "--apply") == 2
    assert all_keys(store) == before and repo.changes == [] and repo.audit == []


@pytest.mark.parametrize("what", ["raw", "purge"])
def test_a_file_held_by_a_stopped_run_is_deleted_by_the_next(
    store: LocalStore, repo: FakeRepository, what: str
) -> None:
    if what == "raw":
        due(repo)
        key = RAW
    else:
        key = f"{TRASHED}/720p.mp4"
        store.put_bytes(key, b"gone")
        repo.expired = [LESSON]
    store.move(key, f".trash/deleting/{key}")
    assert run(store, repo, "--apply") == 0
    assert store.list_keys(".trash/deleting") == [] and not store.exists(key)


def test_a_delete_that_fails_after_the_commit_is_reported(
    store: LocalStore,
    repo: FakeRepository,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken(key: str) -> None:
        raise OSError("s3cretvalue")

    due(repo)
    monkeypatch.setattr(store, "delete", broken)
    assert run(store, repo, "--apply") == 2
    assert repo.changes == [("raw", "lesson-1")]
    assert store.exists(f".trash/deleting/{RAW}")
    err = capsys.readouterr().err
    assert ".trash/deleting/" in err and "s3cretvalue" not in err

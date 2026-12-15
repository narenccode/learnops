"""`video remove` and emptying the trash, with a fake repository and a local media store."""

# ruff: noqa: F811 - the imported fixtures are named as parameters

from dataclasses import replace

import pytest
from test_retention import (
    ENV,
    FOLDER,
    LESSON,
    TRASHED,
    FakeRepository,
    repo,  # noqa: F401 - a fixture
    run,
    store,  # noqa: F401 - a fixture
)

from media_storage.local import LocalStore
from video.retention import messages, remove

WAITING = f".pending/{FOLDER}/lesson.json"
TRASHED_WAITING = f".trash/removed/{WAITING}"


@pytest.fixture
def lesson_store(store: LocalStore) -> LocalStore:
    store.put_bytes(WAITING, b"waiting")
    return store


def take_out(
    store: LocalStore, repo: FakeRepository, *args: str, answer: str = "yes"
) -> int:
    return remove.main(
        [*args],
        env=ENV,
        store=store,
        connect=lambda url: repo,
        ask=lambda prompt: answer,
    )


def test_a_removed_lesson_takes_its_waiting_version_and_both_come_back(
    lesson_store: LocalStore, repo: FakeRepository
) -> None:
    repo.live = [LESSON]
    assert take_out(lesson_store, repo, FOLDER) == 0
    assert lesson_store.list_keys(FOLDER) == [] and not lesson_store.exists(WAITING)
    assert lesson_store.exists(TRASHED_WAITING) and lesson_store.exists(
        f"{TRASHED}/720p.mp4"
    )

    repo.removed = [LESSON]
    assert run(lesson_store, repo, "--restore", FOLDER) == 0
    assert lesson_store.read_bytes(WAITING) == b"waiting"
    assert lesson_store.exists(f"{FOLDER}/720p.mp4")
    assert [action for action, _ in repo.audit] == ["lesson.remove", "lesson.restore"]


@pytest.mark.parametrize("args", [["--check"], ["--dry-run"]])
def test_looking_changes_nothing(
    lesson_store: LocalStore, repo: FakeRepository, args: list[str]
) -> None:
    repo.live = [LESSON]
    assert take_out(lesson_store, repo, FOLDER, *args) == 0
    assert lesson_store.exists(f"{FOLDER}/720p.mp4") and repo.changes == []


@pytest.mark.parametrize("answer", ["", "no", "y"])
def test_removing_needs_a_typed_yes(
    lesson_store: LocalStore, repo: FakeRepository, answer: str
) -> None:
    repo.live = [LESSON]
    assert take_out(lesson_store, repo, FOLDER, answer=answer) == 2
    assert lesson_store.exists(f"{FOLDER}/720p.mp4") and repo.changes == []


def test_a_busy_or_unknown_lesson_is_not_removed(
    lesson_store: LocalStore, repo: FakeRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    assert take_out(lesson_store, repo, FOLDER) == 2
    repo.live, repo.busy = [LESSON], True
    assert take_out(lesson_store, repo, FOLDER, "--check") == 1
    assert take_out(lesson_store, repo, FOLDER) == 2
    assert messages.BUSY in capsys.readouterr().err and repo.changes == []


@pytest.mark.parametrize("name", ["intro", "courses/intro", "../x"])
def test_something_that_is_not_a_lesson_folder_is_refused(
    lesson_store: LocalStore, repo: FakeRepository, name: str
) -> None:
    assert take_out(lesson_store, repo, name) == 2
    assert repo.changes == []


def test_the_trash_of_a_lesson_removed_long_ago_is_emptied(
    store: LocalStore, repo: FakeRepository, capsys: pytest.CaptureFixture[str]
) -> None:
    store.put_bytes(f"{TRASHED}/720p.mp4", b"gone")
    store.put_bytes(TRASHED_WAITING, b"gone")
    repo.expired = [LESSON]
    assert run(store, repo, "--check") == 1
    assert run(store, repo, "--apply", "--dry-run") == 0 and store.exists(
        TRASHED_WAITING
    )
    assert run(store, repo, "--apply") == 0
    assert store.list_keys(".trash/removed") == [] and store.exists(
        f"{FOLDER}/720p.mp4"
    )
    assert [action for action, _ in repo.audit] == ["lesson.purge"]
    capsys.readouterr()
    assert run(store, repo, "--check") == 0  # nothing left to do


@pytest.mark.parametrize(("recent", "code"), [(True, 0), (False, 2)])
def test_a_lesson_with_no_files_is_restorable_only_while_recent(
    repo: FakeRepository, lesson_store: LocalStore, recent: bool, code: int
) -> None:
    for key in lesson_store.list_keys(FOLDER) + lesson_store.list_keys(
        f".pending/{FOLDER}"
    ):
        lesson_store.delete(key)
    repo.removed = [replace(LESSON, restorable=recent)]
    assert run(lesson_store, repo, "--restore", FOLDER) == code


def test_an_expired_lesson_is_not_restored_although_its_files_are_in_the_trash(
    store: LocalStore, repo: FakeRepository
) -> None:
    store.put_bytes(f"{TRASHED}/720p.mp4", b"old")
    repo.removed = [replace(LESSON, restorable=False)]
    assert run(store, repo, "--restore", FOLDER) == 2
    assert store.exists(f"{TRASHED}/720p.mp4") and repo.changes == []

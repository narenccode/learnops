"""FR-V-05 (part): a mentor's title edits, with a local store and a fake database."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from audit_log.entry import AuditError

from media_storage.local import LocalStore
from video.chapters import step
from video.chapters.titles import edit_titles

LESSON = "courses/intro/01-basics/01-welcome"
TARGET = f"{LESSON}/chapters.json"
OLD = [
    {"start": 0, "end": 10, "title": "Welcome", "note": "kept"},
    {"start": 10, "end": 30, "title": "Commits"},
]


class FakeDatabase:
    def __init__(
        self,
        execute_error: bool = False,
        commit_error: type[BaseException] | None = None,
    ):
        self.committed: list[Any] = []
        self.pending: list[Any] = []
        self.execute_error = execute_error
        self.commit_error = commit_error

    def execute(self, query: str, params: Any = None) -> None:
        if self.execute_error:
            raise RuntimeError("s3cretvalue")
        self.pending.append(params)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.pending = []
        yield
        if self.commit_error:
            raise self.commit_error("s3cretvalue")
        self.committed.extend(self.pending)


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    made = LocalStore(tmp_path / "media")
    made.put_bytes(TARGET, json.dumps(OLD).encode())
    return made


def edit(store: LocalStore, database: FakeDatabase, titles: list[Any]) -> int:
    return edit_titles(
        store, database, LESSON, titles,
        iss="https://moodle.invalid", context_id="42", user="7",
        lesson_record="lesson-1", stamp="20261213T100000Z",
    )  # fmt: skip


def stored(store: LocalStore) -> Any:
    return json.loads(store.read_bytes(TARGET))


def test_only_titles_change_and_the_old_file_is_kept(store: LocalStore) -> None:
    database = FakeDatabase()
    assert edit(store, database, ["  Hello   there ", "Commits"]) == 1
    assert stored(store) == [{**OLD[0], "title": "Hello there"}, OLD[1]]
    [backup] = store.list_keys(".trash")
    assert backup.startswith(f".trash/{LESSON}/chapters.20261213T100000Z-")
    assert json.loads(store.read_bytes(backup)) == OLD
    [row] = database.committed
    assert row[:5] == ("video", "7", "chapters.edit", "https://moodle.invalid", "42")
    assert json.loads(row[5]) == {"lesson": "lesson-1", "changed": 1}


def test_two_edits_in_the_same_second_keep_two_backups(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    exists = store.exists
    # Each edit looks before the other has written: no backup is ever seen as taken.
    monkeypatch.setattr(
        store, "exists", lambda key: not key.startswith(".trash/") and exists(key)
    )
    edit(store, FakeDatabase(), ["First", "Commits"])
    edit(store, FakeDatabase(), ["Second", "Commits"])
    kept = [json.loads(store.read_bytes(key)) for key in store.list_keys(".trash")]
    assert sorted(chapters[0]["title"] for chapters in kept) == ["First", "Welcome"]


def test_the_same_titles_write_nothing(store: LocalStore) -> None:
    database = FakeDatabase()
    assert edit(store, database, ["Welcome", "Commits"]) == 0
    assert database.committed == [] and not store.list_keys(".trash")


@pytest.mark.parametrize(
    "titles",
    [["One"], ["a", "b", "c"], ["", "b"], ["a", "x" * 201], ["a‮b", "b"], [None, "b"]],
)
def test_a_bad_edit_changes_nothing(store: LocalStore, titles: list[Any]) -> None:
    database = FakeDatabase()
    with pytest.raises(step.StepError):
        edit(store, database, titles)
    assert stored(store) == OLD and database.pending == []


@pytest.mark.parametrize("content", [None, b"not json", b'[{"title": "x"}]'])
def test_a_missing_or_broken_file_is_refused(
    store: LocalStore, content: bytes | None
) -> None:
    if content is None:
        store.delete(TARGET)
    else:
        store.put_bytes(TARGET, content)
    with pytest.raises(step.StepError):
        edit(store, FakeDatabase(), ["a", "b"])


def test_no_entry_means_no_change(store: LocalStore) -> None:
    with pytest.raises(AuditError):
        edit(store, FakeDatabase(execute_error=True), ["a", "b"])
    assert stored(store) == OLD


def test_a_failed_commit_puts_the_old_titles_back(store: LocalStore) -> None:
    with pytest.raises(step.StepError, match="not changed"):
        edit(store, FakeDatabase(commit_error=RuntimeError), ["a", "b"])
    assert stored(store) == OLD


def test_an_interrupted_commit_puts_the_old_titles_back(store: LocalStore) -> None:
    with pytest.raises(KeyboardInterrupt):
        edit(store, FakeDatabase(commit_error=KeyboardInterrupt), ["a", "b"])
    assert stored(store) == OLD


def test_a_failed_restore_says_how_to_do_it_by_hand(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Breaks(FakeDatabase):
        @contextmanager
        def transaction(self) -> Iterator[None]:
            def broken(*args: object) -> None:
                raise OSError("s3cretvalue")

            yield
            monkeypatch.setattr(store, "put_bytes", broken)
            raise RuntimeError("s3cretvalue")

    with pytest.raises(step.StepError) as error:
        edit(store, Breaks(), ["a", "b"])
    assert TARGET in str(error.value) and ".trash/" in str(error.value)
    assert "s3cretvalue" not in str(error.value)

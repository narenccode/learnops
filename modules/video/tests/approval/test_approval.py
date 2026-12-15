from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from audit_log import AuditError

from media_storage.base import MediaStore, StorageError
from media_storage.config import StorageSettings, create_store
from video.approval import core, messages

FOLDER = "courses/intro/01-a/01-b"
WHO = core.Who("mentor", "https://moodle.invalid", "7")


class Database:
    def __init__(
        self,
        review: str = "draft",
        pending: str | None = None,
        state: str = "ready",
        busy: bool = False,
    ) -> None:
        self.row: tuple[Any, ...] | None = (
            "intro",
            "01-a/01-b",
            state,
            review,
            pending,
        )
        self.busy = busy
        self.asked_busy = False
        self.committed_with: list[str] | None = None
        self.store: MediaStore | None = None
        self.ran: list[str] = []
        self.fail_audit = False

    def execute(self, query: str, params: Any = None) -> "Database":
        if "audit_log" in query and self.fail_audit:
            raise RuntimeError("no grant")
        self.asked_busy = query.startswith("SELECT EXISTS")
        if not self.asked_busy:
            self.ran.append(query.split()[0])
        return self

    def fetchone(self) -> tuple[Any, ...] | None:
        return (self.busy,) if self.asked_busy else self.row

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield
        if self.store is not None:  # what is still waiting at the moment of the commit
            self.committed_with = self.store.list_keys(f".pending/{FOLDER}")


@pytest.fixture
def store(tmp_path: Path) -> MediaStore:
    env = {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "media")}
    made = create_store(StorageSettings.from_env(env))
    made.put_bytes(f"{FOLDER}/720p.mp4", b"old")
    made.put_bytes(f"{FOLDER}/summary.en.md", b"old summary")
    return made


def waiting(store: MediaStore) -> None:
    store.put_bytes(f".pending/{FOLDER}/720p.mp4", b"new")
    store.put_bytes(f".pending/{FOLDER}/lesson.json", b"{}")


def files(store: MediaStore) -> dict[str, bytes]:
    return {key: store.read_bytes(key) for key in store.list_keys("")}


def test_a_first_run_is_approved_and_audited(store: MediaStore) -> None:
    database = Database()
    core.approve(database, store, "id", WHO)
    assert database.ran == ["SELECT", "UPDATE", "INSERT"]


def test_approving_swaps_the_waiting_version_in_and_keeps_the_old_one(
    store: MediaStore,
) -> None:
    waiting(store)
    core.approve(Database("approved", "1.1.0"), store, "id", WHO)
    assert store.read_bytes(f"{FOLDER}/720p.mp4") == b"new"
    assert not store.exists(f"{FOLDER}/summary.en.md")
    assert store.read_bytes(f".trash/replaced/{FOLDER}/720p.mp4") == b"old"
    assert store.list_keys(f".pending/{FOLDER}") == []


def test_if_the_entry_cannot_be_written_every_file_goes_back(store: MediaStore) -> None:
    waiting(store)
    database = Database("approved", "1.1.0")
    database.fail_audit = True
    with pytest.raises(AuditError):
        core.approve(database, store, "id", WHO)
    assert store.read_bytes(f"{FOLDER}/720p.mp4") == b"old"
    assert store.read_bytes(f"{FOLDER}/summary.en.md") == b"old summary"
    assert store.read_bytes(f".pending/{FOLDER}/720p.mp4") == b"new"


@pytest.mark.parametrize(
    ("database", "message"),
    [
        (Database(state="processing"), messages.NOT_READY),
        (Database(busy=True), messages.NOT_READY),
        (Database("approved"), messages.ALREADY),
        (Database("approved", "1.1.0"), messages.FILES_MISSING),
    ],
)
def test_what_cannot_be_approved_is_refused_and_unchanged(
    store: MediaStore, database: Database, message: str
) -> None:
    with pytest.raises(core.Refused, match=message.split(".")[0]):
        core.approve(database, store, "id", WHO)
    assert "UPDATE" not in database.ran
    assert store.read_bytes(f"{FOLDER}/720p.mp4") == b"old"


def test_another_courses_lesson_is_not_found(store: MediaStore) -> None:
    database = Database()
    database.row = None
    for action in (core.approve, core.discard_pending):
        with pytest.raises(core.Refused, match="not in this course"):
            action(database, store, "id", WHO)


def test_discarding_deletes_only_the_waiting_version(store: MediaStore) -> None:
    waiting(store)
    core.discard_pending(Database("approved", "1.1.0"), store, "id", WHO)
    assert store.list_keys(f".pending/{FOLDER}") == []
    assert store.read_bytes(f"{FOLDER}/720p.mp4") == b"old"
    with pytest.raises(core.Refused, match="No newer version"):
        core.discard_pending(Database("approved"), store, "id", WHO)


def test_the_waiting_files_are_gone_before_the_discard_commits(
    store: MediaStore,
) -> None:
    waiting(store)
    database = Database("approved", "1.1.0")
    database.store = store
    core.discard_pending(database, store, "id", WHO)
    assert database.committed_with == []


def test_a_version_still_being_made_is_not_discarded(store: MediaStore) -> None:
    waiting(store)
    with pytest.raises(core.Refused, match=messages.NOT_READY.split(".")[0]):
        core.discard_pending(Database("approved", "1.1.0", busy=True), store, "id", WHO)
    assert store.read_bytes(f".pending/{FOLDER}/720p.mp4") == b"new"


def test_a_discard_that_stops_half_way_can_never_be_approved(
    store: MediaStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting(store)
    delete = store.delete

    def only_the_first(key: str) -> None:
        delete(key)
        monkeypatch.setattr(store, "delete", stop)

    def stop(key: str) -> None:
        raise StorageError("stopped")

    monkeypatch.setattr(store, "delete", only_the_first)
    with pytest.raises(StorageError):
        core.discard_pending(Database("approved", "1.1.0"), store, "id", WHO)
    with pytest.raises(core.Refused, match=messages.FILES_MISSING.split(".")[0]):
        core.approve(Database("approved", "1.1.0"), store, "id", WHO)


@pytest.mark.parametrize("fail", [False, True])
def test_the_older_backup_is_dropped_only_when_the_swap_is_committed(
    store: MediaStore, fail: bool
) -> None:
    waiting(store)
    store.put_bytes(f".trash/replaced/{FOLDER}/720p.mp4", b"older")
    database = Database("approved", "1.1.0")
    database.fail_audit = fail
    if fail:
        with pytest.raises(AuditError):
            core.approve(database, store, "id", WHO)
    else:
        core.approve(database, store, "id", WHO)
    kept = store.read_bytes(f".trash/replaced/{FOLDER}/720p.mp4")
    assert kept == (b"older" if fail else b"old")
    assert store.list_keys(".trash/superseded") == []


def test_the_lesson_file_is_never_missing_while_swapping(
    store: MediaStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.put_bytes(f"{FOLDER}/lesson.json", b"old lesson")
    waiting(store)
    move, seen = store.move, []

    def watched(source: str, destination: str) -> None:
        move(source, destination)
        seen.append(store.exists(f"{FOLDER}/lesson.json"))

    monkeypatch.setattr(store, "move", watched)
    core.approve(Database("approved", "1.1.0"), store, "id", WHO)
    assert seen and all(seen)
    assert store.read_bytes(f"{FOLDER}/lesson.json") == b"{}"
    assert store.read_bytes(f".trash/replaced/{FOLDER}/lesson.json") == b"old lesson"


@pytest.mark.parametrize("working_moves", range(4))  # the swap makes four moves
def test_a_move_that_fails_puts_everything_back(
    store: MediaStore, monkeypatch: pytest.MonkeyPatch, working_moves: int
) -> None:
    store.put_bytes(f"{FOLDER}/lesson.json", b"old lesson")
    waiting(store)
    before, move, calls = files(store), store.move, []

    def fails_once(source: str, destination: str) -> None:
        calls.append(source)
        if len(calls) == working_moves + 1:
            raise StorageError("disk")
        move(source, destination)

    monkeypatch.setattr(store, "move", fails_once)
    with pytest.raises(StorageError):
        core.approve(Database("approved", "1.1.0"), store, "id", WHO)
    assert files(store) == before


def test_an_undo_that_also_fails_carries_on_and_names_the_files(
    store: MediaStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting(store)
    move, calls = store.move, []

    def breaks(source: str, destination: str) -> None:
        calls.append(source)
        if len(calls) in (3, 4):  # the third move, then the first move back
            raise StorageError("disk")
        move(source, destination)

    monkeypatch.setattr(store, "move", breaks)
    with pytest.raises(core.Refused, match="could not be put back") as refused:
        core.approve(Database("approved", "1.1.0"), store, "id", WHO)
    assert isinstance(refused.value.__cause__, StorageError)
    assert f"{FOLDER}/720p.mp4" in str(refused.value)
    assert len(calls) > 4  # it went on after the failed move back


def test_an_interrupt_in_the_middle_of_a_swap_puts_everything_back(
    store: MediaStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting(store)
    before, move, calls = files(store), store.move, []

    def interrupted(source: str, destination: str) -> None:
        calls.append(source)
        if len(calls) == 3:
            raise KeyboardInterrupt
        move(source, destination)

    monkeypatch.setattr(store, "move", interrupted)
    with pytest.raises(KeyboardInterrupt):
        core.approve(Database("approved", "1.1.0"), store, "id", WHO)
    assert files(store) == before


@pytest.mark.parametrize("served_manifest", [True, False])
def test_the_lesson_file_is_moved_in_after_every_other_new_file(
    store: MediaStore, monkeypatch: pytest.MonkeyPatch, served_manifest: bool
) -> None:
    """The guide accepted the swap on this order (issue 112, 15 December): the new version takes effect
    when `lesson.json` changes, and what it no longer has goes to the trash only after that."""
    if served_manifest:
        store.put_bytes(f"{FOLDER}/lesson.json", b"old lesson")
    waiting(store)
    store.put_bytes(f".pending/{FOLDER}/captions.en.vtt", b"new captions")
    store.put_bytes(f".pending/{FOLDER}/chapters.json", b"[]")
    moves: list[tuple[str, str]] = []
    move = store.move

    def recorded(source: str, destination: str) -> None:
        moves.append((source, destination))
        move(source, destination)

    monkeypatch.setattr(store, "move", recorded)
    core.approve(Database("approved", "1.1.0"), store, "id", WHO)

    manifest = f"{FOLDER}/lesson.json"
    last = [i for i, (_, to) in enumerate(moves) if to == manifest]
    assert len(last) == 1  # lesson.json is put in place once
    new_files = [i for i, (src, to) in enumerate(moves) if src.startswith(".pending/")]
    assert len(new_files) == 4 and all(i < last[0] for i in new_files if i != last[0])
    gone = [i for i, (src, _) in enumerate(moves) if src == f"{FOLDER}/summary.en.md"]
    assert gone and all(i > last[0] for i in gone)

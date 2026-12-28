"""FR-V-01, FR-V-02, SEC-02, SEC-05: the tusd hooks, with a fake session source and table."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gateway_session import SESSION_COOKIE
from media_storage.base import StorageError
from media_storage.local import LocalStore
from video.uploads import hooks
from video.uploads.access import UploadRef
from video.uploads.checks import UploadLimits

from upload_fakes import (
    ADMIN,
    BASE,
    COOKIE,
    CSRF,
    ISS,
    LESSON,
    MENTOR,
    OTHER_MENTOR,
    FakeUploads,
    Sessions,
)

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100


def request(cookie: str | None = COOKIE, csrf: bool = True) -> dict[str, Any]:
    header: dict[str, list[str]] = {}
    if cookie:
        header["Cookie"] = [f"{SESSION_COOKIE}={cookie}"]
    if csrf:
        header |= {name.lower(): [value] for name, value in CSRF.items()}
    return {"Method": "POST", "URI": "/uploads/", "Header": header}


def create(
    size: int = 1000,
    filename: str = "lecture.mp4",
    role: str = "main",
    lesson: str = LESSON,
    **extra: Any,
) -> dict[str, Any]:
    meta = {"filename": filename, "lesson": lesson, "role": role}
    return {
        "Type": "pre-create",
        "Event": {
            "Upload": {"Size": size, "MetaData": meta},
            "HTTPRequest": request(**extra),
        },
    }


@pytest.fixture
def uploads() -> FakeUploads:
    return FakeUploads()


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    return LocalStore(tmp_path / "media")


def make(uploads: FakeUploads, store: LocalStore, who: Any = MENTOR) -> hooks.Hooks:
    return hooks.Hooks(
        Sessions(who), uploads, store, UploadLimits(max_bytes=10_000), BASE
    )


def refused(answer: dict[str, Any]) -> int | None:
    return answer["HTTPResponse"]["StatusCode"] if answer.get("RejectUpload") else None


def test_a_mentor_of_the_course_starts_an_upload(
    uploads: FakeUploads, store: LocalStore
) -> None:
    answer = hooks.handle(make(uploads, store), create())
    tus_id = answer["ChangeFileInfo"]["ID"]
    assert len(tus_id) == 32 and uploads.rows[tus_id].lesson_id == LESSON
    assert uploads.rows[tus_id].sub == MENTOR.sub and uploads.sizes[tus_id] == 1000


@pytest.mark.parametrize(
    ("what", "status"),
    [
        ({"cookie": None}, 401),
        ({"csrf": False}, 403),
        ({"filename": "notes.pdf"}, 400),
        ({"filename": "lecture"}, 400),
        ({"size": 0}, 400),
        ({"size": 10_001}, 400),
        ({"role": "audio"}, 400),
        ({"lesson": "not-a-lesson"}, 404),
    ],
)
def test_a_bad_request_starts_nothing(
    uploads: FakeUploads, store: LocalStore, what: dict[str, Any], status: int
) -> None:
    answer = hooks.handle(make(uploads, store), create(**what))
    assert refused(answer) == status and not uploads.rows


def test_another_course_or_another_platform_sees_no_such_lesson(
    uploads: FakeUploads, store: LocalStore
) -> None:
    assert refused(hooks.handle(make(uploads, store, OTHER_MENTOR), create())) == 404
    assert not uploads.rows


def test_an_administrator_may_upload_to_any_course(
    uploads: FakeUploads, store: LocalStore
) -> None:
    assert "ChangeFileInfo" in hooks.handle(make(uploads, store, ADMIN), create())


def test_a_lesson_gets_one_file_per_role(
    uploads: FakeUploads, store: LocalStore
) -> None:
    made = make(uploads, store)
    assert "ChangeFileInfo" in hooks.handle(made, create())
    assert refused(hooks.handle(made, create())) == 409
    assert "ChangeFileInfo" in hooks.handle(made, create(role="camera"))


@pytest.mark.parametrize("role", ["camera", "screen"])
@pytest.mark.parametrize("filename", ["a.mov", "a.mkv", "a.webm"])
def test_a_camera_or_screen_video_must_be_an_mp4(
    uploads: FakeUploads, store: LocalStore, role: str, filename: str
) -> None:
    answer = hooks.handle(make(uploads, store), create(role=role, filename=filename))
    assert refused(answer) == 400 and not uploads.rows
    assert "mp4" in answer["HTTPResponse"]["Body"]


@pytest.mark.parametrize("role", ["camera", "screen"])
def test_a_camera_or_screen_mp4_is_accepted_and_the_lecture_keeps_all_four_types(
    uploads: FakeUploads, store: LocalStore, role: str
) -> None:
    made = make(uploads, store)
    assert "ChangeFileInfo" in hooks.handle(made, create(role=role, filename="a.MP4"))
    for name in ("a.mov", "a.mkv", "a.webm"):
        assert "ChangeFileInfo" in hooks.handle(
            make(FakeUploads(), store), create(filename=name)
        )


def test_a_camera_file_renamed_to_another_type_after_the_start_is_refused_at_the_end(
    uploads: FakeUploads, store: LocalStore
) -> None:
    made = make(uploads, store)
    tus_id = str(hooks.handle(made, create(role="camera"))["ChangeFileInfo"]["ID"])
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(
        made, finish(tus_id, "other.mov")
    )  # the declared name changed between start and finish
    assert uploads.rows[tus_id].state == "aborted" and not uploads.finished


def finish(tus_id: str, filename: str = "lecture.mp4") -> dict[str, Any]:
    return {
        "Type": "post-finish",
        "Event": {"Upload": {"ID": tus_id, "MetaData": {"filename": filename}}},
    }


def started(uploads: FakeUploads, store: LocalStore) -> str:
    made = make(uploads, store)
    return str(hooks.handle(made, create())["ChangeFileInfo"]["ID"])


def test_a_finished_video_is_checked_moved_and_recorded(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    store.put_bytes(f"tus/{tus_id}.info", b"{}")
    assert hooks.handle(make(uploads, store), finish(tus_id)) == {}
    key = f"raw/{LESSON}/main.mp4"
    assert uploads.finished[tus_id] == key and store.read_bytes(key) == MP4
    assert not store.exists(f"tus/{tus_id}") and not store.exists(f"tus/{tus_id}.info")


def test_a_file_that_is_not_a_video_is_removed_and_the_upload_stopped(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", b"#EXTM3U\n#EXT-X-VERSION:3\n" * 20)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert uploads.rows[tus_id].state == "aborted" and not uploads.finished
    assert not store.exists(f"tus/{tus_id}") and not store.list_keys("raw")


def test_finishing_twice_or_an_unknown_upload_changes_nothing(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    made = make(uploads, store)
    hooks.handle(made, finish(tus_id))
    hooks.handle(made, finish(tus_id))
    hooks.handle(made, finish("0" * 32))
    assert list(uploads.finished) == [tus_id]


class DatabaseDown(FakeUploads):
    """`finish` fails the first `failures` times, as when the database is briefly unreachable."""

    def __init__(self, failures: int = 1) -> None:
        super().__init__()
        self.failures = failures

    def finish(self, tus_id: str, key: str) -> bool:
        if self.failures:
            self.failures -= 1
            raise ConnectionError("database unreachable")
        return super().finish(tus_id, key)


class StateChangedMeanwhile(FakeUploads):
    """Another call changes the upload between the file move and `finish`, so `finish` says False."""

    def __init__(self, becomes: str) -> None:
        super().__init__()
        self.becomes = becomes

    def finish(self, tus_id: str, key: str) -> bool:
        row = self.rows[tus_id]
        self.rows[tus_id] = UploadRef(
            row.id,
            row.lesson_id,
            row.role,
            row.iss,
            row.sub,
            row.context_id,
            self.becomes,
        )
        if self.becomes == "complete":
            self.finished[tus_id] = key
        return False


def test_a_database_failure_after_the_move_puts_the_file_back_and_a_retry_succeeds(
    store: LocalStore,
) -> None:
    uploads = DatabaseDown()
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    made = make(uploads, store)
    with pytest.raises(ConnectionError):
        hooks.handle(made, finish(tus_id))
    assert uploads.rows[tus_id].state == "in_progress"
    assert store.read_bytes(f"tus/{tus_id}") == MP4 and not store.list_keys("raw")
    hooks.handle(
        made, finish(tus_id)
    )  # the same call again, now that the database is back
    assert uploads.finished[tus_id] == f"raw/{LESSON}/main.mp4"
    assert store.read_bytes(f"raw/{LESSON}/main.mp4") == MP4
    assert not store.exists(f"tus/{tus_id}")


def test_a_retry_finds_the_file_already_moved_when_it_could_not_be_put_back(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    store.put_bytes(f"raw/{LESSON}/main.mp4", MP4)  # moved by a call that then failed
    hooks.handle(make(uploads, store), finish(tus_id))
    assert uploads.finished[tus_id] == f"raw/{LESSON}/main.mp4"
    assert uploads.rows[tus_id].state == "complete"


def test_a_file_that_is_in_neither_place_stops_the_upload(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert uploads.rows[tus_id].state == "aborted" and not uploads.finished


def test_an_upload_stopped_during_finishing_leaves_no_unreferenced_file(
    store: LocalStore,
) -> None:
    uploads = StateChangedMeanwhile("aborted")
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    store.put_bytes(f"tus/{tus_id}.info", b"{}")
    hooks.handle(make(uploads, store), finish(tus_id))
    assert not store.list_keys("raw") and not store.list_keys("tus")


class StoppedThenDatabaseFails(FakeUploads):
    """The stop call lands between the file move and `finish`, and then `finish` fails."""

    def finish(self, tus_id: str, key: str) -> bool:
        self.abort(tus_id)
        raise ConnectionError("database unreachable")


def test_a_stop_during_finishing_followed_by_a_database_failure_leaves_no_file(
    store: LocalStore,
) -> None:
    uploads = StoppedThenDatabaseFails()
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    store.put_bytes(f"tus/{tus_id}.info", b"{}")
    with pytest.raises(ConnectionError):
        hooks.handle(make(uploads, store), finish(tus_id))
    assert not store.list_keys("raw") and not store.list_keys("tus")


def test_a_newer_upload_that_is_only_in_progress_does_not_keep_the_old_raw_file(
    store: LocalStore,
) -> None:
    """An upload in progress has recorded no file, so it owns nothing: the stopped upload's file goes."""
    uploads = StoppedThenDatabaseFails()
    tus_id = started(uploads, store)
    uploads.rows["b" * 32] = UploadRef(
        "9", LESSON, "main", ISS, "7", "42", "in_progress"
    )
    store.put_bytes(f"tus/{tus_id}", MP4)
    with pytest.raises(ConnectionError):
        hooks.handle(make(uploads, store), finish(tus_id))
    assert not store.list_keys("raw") and not store.exists(f"tus/{tus_id}")


def test_a_file_a_completed_newer_upload_recorded_is_not_removed_by_a_stopped_one(
    store: LocalStore,
) -> None:
    uploads = StoppedThenDatabaseFails()
    tus_id = started(uploads, store)
    newer = "b" * 32
    uploads.rows[newer] = UploadRef("9", LESSON, "main", ISS, "7", "42", "complete")
    uploads.finished[newer] = f"raw/{LESSON}/main.mp4"
    store.put_bytes(f"tus/{tus_id}", MP4)
    with pytest.raises(ConnectionError):
        hooks.handle(make(uploads, store), finish(tus_id))
    assert store.exists(f"raw/{LESSON}/main.mp4") and not store.exists(f"tus/{tus_id}")


def test_an_upload_finished_by_a_concurrent_call_keeps_its_file(
    store: LocalStore,
) -> None:
    uploads = StateChangedMeanwhile("complete")
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert store.read_bytes(f"raw/{LESSON}/main.mp4") == MP4


def test_a_stopped_upload_removes_its_raw_file_when_a_newer_one_is_only_in_progress(
    store: LocalStore,
) -> None:
    uploads = StateChangedMeanwhile("aborted")
    tus_id = started(uploads, store)
    uploads.rows["b" * 32] = UploadRef(
        "9", LESSON, "main", ISS, "7", "42", "in_progress"
    )
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert not store.list_keys("raw")


def test_a_stopped_upload_keeps_a_raw_file_a_completed_newer_upload_recorded(
    store: LocalStore,
) -> None:
    uploads = StateChangedMeanwhile("aborted")
    tus_id = started(uploads, store)
    newer = "b" * 32
    uploads.rows[newer] = UploadRef("9", LESSON, "main", ISS, "7", "42", "complete")
    uploads.finished[newer] = f"raw/{LESSON}/main.mp4"
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert store.exists(f"raw/{LESSON}/main.mp4")


def test_the_resume_point_is_kept_as_chunks_arrive(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    hooks.handle(
        make(uploads, store),
        {"Type": "post-receive", "Event": {"Upload": {"ID": tus_id, "Offset": 500}}},
    )
    assert uploads.offsets[tus_id] == 500


def test_a_stopped_upload_is_aborted_and_its_file_removed(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", b"part")
    hooks.handle(
        make(uploads, store),
        {"Type": "post-terminate", "Event": {"Upload": {"ID": tus_id}}},
    )
    assert uploads.rows[tus_id].state == "aborted" and not store.exists(f"tus/{tus_id}")
    assert "ChangeFileInfo" in hooks.handle(
        make(uploads, store), create()
    )  # it can be started again


def test_the_session_cookie_is_found_among_others() -> None:
    assert (
        hooks.session_cookie(
            {"Header": {"cookie": [f"a=1; {SESSION_COOKIE}=abc; b=2"]}}
        )
        == "abc"
    )
    assert hooks.session_cookie({"Header": {"Cookie": [SESSION_COOKIE]}}) is None
    assert hooks.session_cookie({}) is None


class OverlappingFinish(LocalStore):
    """The other finish call moves the file after this call saw it in `tus/`, before it could read it."""

    def read_head(self, key: str, length: int) -> bytes:
        tus_id = key.removeprefix("tus/")
        self.move(key, f"raw/{LESSON}/main.mp4")
        raise StorageError(f"{tus_id} was moved by another call")


def test_two_overlapping_finish_calls_keep_the_file_and_record_it(
    uploads: FakeUploads, tmp_path: Path
) -> None:
    store = OverlappingFinish(tmp_path / "media")
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert uploads.rows[tus_id].state == "complete"
    assert uploads.finished[tus_id] == f"raw/{LESSON}/main.mp4"
    assert store.read_bytes(f"raw/{LESSON}/main.mp4") == MP4


def test_a_file_that_cannot_be_read_and_is_not_moved_still_stops_the_upload(
    uploads: FakeUploads, tmp_path: Path
) -> None:
    class Unreadable(LocalStore):
        def read_head(self, key: str, length: int) -> bytes:
            raise StorageError("disk error")

    store = Unreadable(tmp_path / "media")
    tus_id = started(uploads, store)
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert uploads.rows[tus_id].state == "aborted" and not uploads.finished
    assert not store.list_keys("raw") and not store.exists(f"tus/{tus_id}")


def test_an_upload_that_is_not_in_progress_is_not_touched_by_a_finish_call(
    uploads: FakeUploads, store: LocalStore
) -> None:
    tus_id = started(uploads, store)
    uploads.abort(tus_id)
    store.put_bytes(f"tus/{tus_id}", MP4)
    hooks.handle(make(uploads, store), finish(tus_id))
    assert store.exists(f"tus/{tus_id}") and not store.list_keys("raw")
    assert not uploads.finished


def test_an_upload_of_deferred_size_is_refused(
    uploads: FakeUploads, store: LocalStore
) -> None:
    event = create()
    event["Event"]["Upload"]["SizeIsDeferred"] = True
    assert refused(hooks.handle(make(uploads, store), event)) == 400
    assert not uploads.rows

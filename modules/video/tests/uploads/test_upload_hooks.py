"""FR-V-01, FR-V-02, SEC-02, SEC-05: the tusd hooks, with a fake session source and table."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gateway_session import SESSION_COOKIE
from media_storage.local import LocalStore
from video.uploads import hooks
from video.uploads.checks import UploadLimits

from upload_fakes import (
    ADMIN,
    BASE,
    COOKIE,
    CSRF,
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

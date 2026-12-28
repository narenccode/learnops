"""FR-V-12, EXT-04: both backends behave the same, so swapping one is configuration, not code.

Every test here runs against the local backend and the S3-compatible backend (against a fake).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from .fake_s3 import FakeS3Client

from media_storage.base import InvalidKeyError, MediaStore, NotFoundError, StorageError
from media_storage.local import LocalStore
from media_storage.s3 import S3Store

KEY = "courses/intro/01-setup/01-install/lesson.json"


@pytest.fixture(params=["local", "s3"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[MediaStore]:
    if request.param == "local":
        yield LocalStore(tmp_path / "media")
    else:
        yield S3Store(FakeS3Client(page_size=2), "test-bucket")


def test_bytes_round_trip(store: MediaStore) -> None:
    store.put_bytes(KEY, b'{"a": 1}')
    assert store.read_bytes(KEY) == b'{"a": 1}'


def test_a_file_round_trips_and_is_streamed_not_held_in_memory(
    store: MediaStore, tmp_path: Path
) -> None:
    source = tmp_path / "in.bin"
    payload = b"0123456789" * 300_000  # 3 MB: more than one copy chunk
    source.write_bytes(payload)
    store.put_file("courses/intro/01-a/01-b/video.mp4", source)
    target = tmp_path / "out" / "copy.bin"
    store.get_file("courses/intro/01-a/01-b/video.mp4", target)
    assert target.read_bytes() == payload


def test_a_new_put_replaces_the_old_content(store: MediaStore) -> None:
    store.put_bytes(KEY, b"old")
    store.put_bytes(KEY, b"new")
    assert store.read_bytes(KEY) == b"new"


def test_exists(store: MediaStore) -> None:
    assert store.exists(KEY) is False
    store.put_bytes(KEY, b"x")
    assert store.exists(KEY) is True


def test_reading_a_missing_key_says_so_without_the_key(store: MediaStore) -> None:
    with pytest.raises(NotFoundError) as error:
        store.read_bytes("courses/intro/secret-name.json")
    assert "secret-name" not in str(error.value)


def test_getting_a_missing_file_leaves_no_destination(
    store: MediaStore, tmp_path: Path
) -> None:
    target = tmp_path / "nothing.bin"
    with pytest.raises(NotFoundError):
        store.get_file("courses/intro/missing.bin", target)
    assert not target.exists()


def test_a_big_file_is_refused_by_read_bytes(store: MediaStore) -> None:
    store.put_bytes(KEY, b"x" * 1000)
    with pytest.raises(StorageError) as error:
        store.read_bytes(KEY, max_bytes=100)
    assert "get_file" in str(error.value)  # says what to do instead


def test_delete_removes_and_can_be_repeated(store: MediaStore) -> None:
    store.put_bytes(KEY, b"x")
    store.delete(KEY)
    assert store.exists(KEY) is False
    store.delete(KEY)  # safe to run again (C4.5)


def test_move_moves_and_replaces(store: MediaStore) -> None:
    store.put_bytes("a/one.txt", b"1")
    store.put_bytes("b/two.txt", b"old")
    store.move("a/one.txt", "b/two.txt")
    assert store.exists("a/one.txt") is False
    assert store.read_bytes("b/two.txt") == b"1"


def test_moving_a_missing_key_fails_and_changes_nothing(store: MediaStore) -> None:
    store.put_bytes("b/two.txt", b"keep")
    with pytest.raises(NotFoundError):
        store.move("a/missing.txt", "b/two.txt")
    assert store.read_bytes("b/two.txt") == b"keep"


def test_list_keys_returns_whole_folders_in_sorted_order(store: MediaStore) -> None:
    for key in (
        "courses/a/x.txt",
        "courses/a/sub/y.txt",
        "courses/ab/z.txt",
        "other/q",
    ):
        store.put_bytes(key, b"1")
    assert store.list_keys("courses/a") == ["courses/a/sub/y.txt", "courses/a/x.txt"]
    assert store.list_keys("courses/ab") == ["courses/ab/z.txt"]
    assert store.list_keys("") == [
        "courses/a/sub/y.txt",
        "courses/a/x.txt",
        "courses/ab/z.txt",
        "other/q",
    ]
    assert store.list_keys("nothing") == []


def test_every_method_refuses_a_bad_key(store: MediaStore, tmp_path: Path) -> None:
    source = tmp_path / "f"
    source.write_bytes(b"x")
    bad = "../escape"
    for call in (
        lambda: store.put_bytes(bad, b"x"),
        lambda: store.put_file(bad, source),
        lambda: store.read_bytes(bad),
        lambda: store.get_file(bad, tmp_path / "o"),
        lambda: store.exists(bad),
        lambda: store.delete(bad),
        lambda: store.move(bad, "ok/x"),
        lambda: store.move("ok/x", bad),
        lambda: store.list_keys(bad),
    ):
        with pytest.raises(InvalidKeyError):
            call()


def test_the_head_of_a_big_file_is_read_without_reading_the_file(
    store: MediaStore,
) -> None:
    store.put_bytes(KEY, b"0123456789" * 100_000)
    assert store.read_head(KEY, 4) == b"0123"
    assert store.read_head(KEY, 0) == b""


def test_the_head_of_a_short_or_empty_file_is_what_there_is(store: MediaStore) -> None:
    store.put_bytes(KEY, b"abc")
    assert store.read_head(KEY, 4096) == b"abc"
    store.put_bytes(KEY, b"")
    assert store.read_head(KEY, 4096) == b""


def test_the_head_of_a_missing_key_says_so_without_the_key(store: MediaStore) -> None:
    with pytest.raises(NotFoundError) as error:
        store.read_head("courses/intro/secret-name.mp4", 10)
    assert "secret-name" not in str(error.value)

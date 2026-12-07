"""FR-V-12: what is specific to the local-folder backend (writes, folders, symlinks)."""

import os
from pathlib import Path

import pytest

from video.storage.base import InvalidKeyError, StorageError
from video.storage.local import LocalStore


def test_the_root_is_created_and_files_land_inside_it(tmp_path: Path) -> None:
    root = tmp_path / "media"
    store = LocalStore(root)
    store.put_bytes("courses/intro/a.txt", b"hello")
    assert (root / "courses" / "intro" / "a.txt").read_bytes() == b"hello"


def test_a_failed_write_leaves_no_partial_file_and_no_temporary_file(
    tmp_path: Path,
) -> None:
    store = LocalStore(tmp_path / "media")
    store.put_bytes("a/x.bin", b"original")
    with pytest.raises(StorageError):
        store.put_file("a/x.bin", tmp_path / "does-not-exist")
    assert store.read_bytes("a/x.bin") == b"original"
    leftovers = [p for p in (tmp_path / "media").rglob("*") if p.is_file()]
    assert [p.name for p in leftovers] == ["x.bin"]


def test_temporary_files_are_never_listed(tmp_path: Path) -> None:
    store = LocalStore(tmp_path / "media")
    store.put_bytes("a/x.bin", b"1")
    temp = tmp_path / "media" / ".tmp-uploads"
    temp.mkdir(exist_ok=True)
    (temp / "half-written").write_bytes(b"partial")
    assert store.list_keys("") == ["a/x.bin"]


def test_a_symlink_that_leaves_the_root_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"top secret")
    root = tmp_path / "media"
    root.mkdir()
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks cannot be created on this machine")
    store = LocalStore(root)
    with pytest.raises(InvalidKeyError):
        store.read_bytes("link/secret.txt")
    with pytest.raises(InvalidKeyError):
        store.put_bytes("link/new.txt", b"x")
    assert not (outside / "new.txt").exists()


def test_listing_does_not_follow_a_symlink_out_of_the_root(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_bytes(b"x")
    root = tmp_path / "media"
    (root / "a").mkdir(parents=True)
    (root / "a" / "ok.txt").write_bytes(b"1")
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks cannot be created on this machine")
    assert LocalStore(root).list_keys("") == ["a/ok.txt"]


def test_error_messages_do_not_show_the_root_folder(tmp_path: Path) -> None:
    store = LocalStore(tmp_path / "private-root-name")
    with pytest.raises(StorageError) as error:
        store.read_bytes("missing/file.txt")
    assert "private-root-name" not in str(error.value)

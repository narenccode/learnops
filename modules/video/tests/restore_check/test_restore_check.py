"""OPS-08: a restored store must hold every file the database and the manifests expect."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from media_storage.local import LocalStore
from video.restore_check.cli import main

FOLDER = "courses/intro/01-basics/01-welcome"
RAW = f"{FOLDER}/raw/main.mp4"
MANIFEST = {
    "schema": "learnops.lesson/v1",
    "course_slug": "intro",
    "lesson_id": "01-basics/01-welcome",
    "title": "Welcome",
    "duration_s": 10,
    "tracks": [{"role": "main", "file": "720p.mp4", "height": 720}],
    "captions": [{"lang": "en", "file": "captions.en.vtt"}],
    "transcript": "transcript.en.json",
    "chapters": "chapters.json",
    "slides": "slides.json",
}
FILES = (
    "720p.mp4",
    "poster.jpg",
    "captions.en.vtt",
    "transcript.en.json",
    "chapters.json",
)
THUMB = "slides/0.jpg"


class Repository:
    def raw_keys(self) -> list[str]:
        return [RAW]

    def ready_folders(self) -> list[str]:
        return [FOLDER]


def restored(root: Path) -> None:
    store = LocalStore(root)
    for name in (*FILES, THUMB):
        store.put_bytes(f"{FOLDER}/{name}", b"x")
    store.put_bytes(
        f"{FOLDER}/slides.json", json.dumps([{"t": 0, "thumb": THUMB}]).encode()
    )
    store.put_bytes(f"{FOLDER}/lesson.json", json.dumps(MANIFEST).encode())
    store.put_bytes(RAW, b"x")


def run(root: Path, *args: str) -> int:
    env = {
        "VIDEO_DATABASE_URL": "unused",
        "MEDIA_STORAGE": "local",
        "MEDIA_ROOT": str(root),
    }
    return main(list(args), env=env, connect=lambda url: Repository())


def test_a_complete_restore_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    restored(tmp_path)
    assert run(tmp_path, "--check") == 0
    assert "nothing is missing" in capsys.readouterr().out


@pytest.mark.parametrize(
    "name", [*FILES, THUMB, "slides.json", "lesson.json", "raw/main.mp4"]
)
def test_each_missing_file_is_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    restored(tmp_path)
    LocalStore(tmp_path).delete(f"{FOLDER}/{name}")
    assert run(tmp_path) == 1
    out = capsys.readouterr().out
    assert FOLDER in out


def test_a_driver_error_does_not_show_the_address(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def connect(url: str) -> Repository:
        raise OSError(f"cannot reach {url}")

    env = {"VIDEO_DATABASE_URL": "postgresql://u:secret@h/db"}
    assert main([], env=env, connect=connect) == 2
    assert "secret" not in capsys.readouterr().err


def test_the_connection_is_opened_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    import psycopg

    from video.restore_check.cli import _Postgres

    seen: dict[str, object] = {}
    monkeypatch.setattr(psycopg, "connect", lambda url, **options: seen.update(options))
    _Postgres("postgresql://unused")
    assert "default_transaction_read_only=on" in str(seen["options"])

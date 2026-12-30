"""Put `video` and the shared libraries on the path, and make made-up lesson folders."""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

MODULE_ROOT = Path(__file__).resolve().parents[2]
for folder in (MODULE_ROOT, MODULE_ROOT.parents[1] / "libs"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

FOLDER = "courses/intro/01-basics/01-welcome"


@pytest.fixture
def make_lesson(tmp_path: Path) -> Callable[..., Any]:
    """Write a made-up lesson and return its media store. Media files hold placeholder bytes.

    `roles` are the tracks of the manifest; `manifest` overrides its fields; `files` adds or
    replaces files (None removes one).
    """
    from media_storage.local import LocalStore

    def make(
        roles: tuple[str, ...] = ("main",),
        manifest: dict[str, Any] | None = None,
        files: dict[str, str | None] | None = None,
    ) -> LocalStore:
        names = {"main": "720p.mp4", "main-low": "360p.mp4"}
        tracks = [{"role": r, "file": names.get(r, f"{r}.mp4")} for r in roles]
        document = {
            "schema": "learnops.lesson/v1",
            "course_slug": "intro",
            "lesson_id": "01-basics/01-welcome",
            "title": "Welcome",
            "duration_s": 60,
            "tracks": tracks,
            "captions": [{"lang": "en", "file": "captions.en.vtt"}],
            "transcript": "transcript.en.json",
            "chapters": "chapters.json",
            "slides": "slides.json",
            "cues": "cues.json",
            **(manifest or {}),
        }
        content: dict[str, str | None] = {
            **{str(track["file"]): "video" for track in tracks},
            "poster.jpg": "image",
            "captions.en.vtt": "WEBVTT\n",
            "chapters.json": json.dumps([{"start": 0, "end": 30, "title": "Hello"}]),
            "slides.json": json.dumps([{"t": 5, "thumb": "slides/001.jpg"}]),
            "slides/001.jpg": "image",
            "cues.json": json.dumps(
                [{"t": 30, "type": "h5p", "ref": "check-01", "label": "Check"}]
            ),
            "lesson.json": json.dumps(document),
            **(files or {}),
        }
        for name, text in content.items():
            if text is None:
                continue
            path = tmp_path / FOLDER / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return LocalStore(tmp_path)

    return make

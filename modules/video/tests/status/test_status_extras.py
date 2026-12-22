"""FR-V-10: what the lesson page shows from the lesson folder. A local store in a temp folder; test data."""

import json
from pathlib import Path

import pytest

from media_storage.config import StorageSettings, create_store
from video.status.extras import read_extras

FOLDER = "courses/intro/01-a/01-b"


@pytest.fixture
def store(tmp_path: Path):  # type: ignore[no-untyped-def]
    return create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "m")}
        )
    )


def put(store, name: str, content: object) -> None:  # type: ignore[no-untyped-def]
    data = content if isinstance(content, bytes) else json.dumps(content).encode()
    store.put_bytes(f"{FOLDER}/{name}", data)


def test_a_lesson_with_nothing_yet_has_empty_lists(store) -> None:  # type: ignore[no-untyped-def]
    assert read_extras(store, FOLDER) == {
        "chapters": [],
        "slides": [],
        "captions_preview": [],
        "summary": "",
    }


def test_chapters_slides_and_the_first_cues_are_read(store) -> None:  # type: ignore[no-untyped-def]
    put(store, "chapters.json", [{"start": 0, "end": 5, "title": "One", "extra": 1}])
    put(store, "slides.json", [{"t": 1.5, "thumb": "slides/1.jpg"}])
    cues = "WEBVTT\n\n" + "\n\n".join(
        f"00:00:0{i}.000 --> 00:00:0{i + 1}.000\nline {i}" for i in range(8)
    )
    put(store, "captions.en.vtt", cues.encode())
    found = read_extras(store, FOLDER)
    assert found["chapters"] == [{"start": 0, "end": 5, "title": "One"}]
    assert found["slides"] == [{"t": 1.5, "thumb": "slides/1.jpg"}]
    assert found["captions_preview"] == [f"line {i}" for i in range(5)]


@pytest.mark.parametrize(
    "bad",
    [b"{not json", b"{}", b"[1]", b'[{"start": "0", "end": 1, "title": "x"}]'],
)
def test_an_invalid_chapters_file_is_left_out_not_an_error(store, bad: bytes) -> None:  # type: ignore[no-untyped-def]
    put(store, "chapters.json", bad)
    assert read_extras(store, FOLDER)["chapters"] == []


@pytest.mark.parametrize("thumb", ["../x.jpg", "slides/../../x.jpg", "other/1.jpg", 5])
def test_a_thumbnail_outside_slides_is_not_offered(store, thumb: object) -> None:  # type: ignore[no-untyped-def]
    put(store, "slides.json", [{"t": 1, "thumb": thumb}])
    assert read_extras(store, FOLDER)["slides"] == []


def test_the_summary_is_read_as_plain_text(store) -> None:  # type: ignore[no-untyped-def]
    put(store, "summary.en.md", "  A short summary.\n\nSecond paragraph.\n".encode())
    assert (
        read_extras(store, FOLDER)["summary"] == "A short summary.\n\nSecond paragraph."
    )


def test_a_summary_that_is_not_text_or_too_large_is_left_out(store) -> None:  # type: ignore[no-untyped-def]
    put(
        store, "summary.en.md", b"x" * 20_000
    )  # the step writes at most 4000 characters
    assert read_extras(store, FOLDER)["summary"] == ""
    put(store, "summary.en.md", b"\xff\xfeok")
    assert (
        "\ufffd" in read_extras(store, FOLDER)["summary"]
    )  # bad bytes are replaced, not an error

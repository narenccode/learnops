"""What the lesson page shows beyond the steps: chapters, slide thumbnails, a captions preview and the AI summary draft
(FR-V-10, FR-V-06).

Everything is read from the lesson's own folder in the media store. A missing, unreadable or invalid file
is simply left out: the page must still open while a lesson is half processed. Paths are relative (C-08).
"""

from __future__ import annotations

import json
from typing import Any, Final

from media_storage.base import MediaStore, StorageError

PREVIEW_CUES: Final = 5
MAX_BYTES: Final = 2_000_000
MAX_SLIDES: Final = 500
MAX_SUMMARY_BYTES: Final = (
    16_000  # the step writes at most 4000 characters; a larger file is not ours
)


def _json(store: MediaStore, key: str) -> Any:
    try:
        if not store.exists(key):
            return None
        return json.loads(store.read_bytes(key, max_bytes=MAX_BYTES))
    except (StorageError, ValueError, RecursionError):
        return None


def _chapters(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    found = []
    for item in value:
        if not isinstance(item, dict):
            return []
        start, end, title = item.get("start"), item.get("end"), item.get("title")
        if not (
            isinstance(start, int | float)
            and isinstance(end, int | float)
            and isinstance(title, str)
        ):
            return []
        found.append({"start": start, "end": end, "title": title})
    return found


def _slides(value: Any, folder: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    found = []
    for item in value[:MAX_SLIDES]:
        if not isinstance(item, dict):
            return []
        t, thumb = item.get("t"), item.get("thumb")
        # Under slides/ and never a path that climbs: the page builds the address from it.
        if not (
            isinstance(t, int | float)
            and isinstance(thumb, str)
            and thumb.startswith("slides/")
            and ".." not in thumb.split("/")
        ):
            return []
        found.append({"t": t, "thumb": thumb})
    return found


def _captions(store: MediaStore, key: str) -> list[str]:
    try:
        if not store.exists(key):
            return []
        text = store.read_bytes(key, max_bytes=MAX_BYTES).decode("utf-8", "replace")
    except StorageError:
        return []
    cues: list[str] = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        lines = [line for line in block.split("\n") if line.strip()]
        spoken = [
            line
            for line in lines
            if "-->" not in line and not line.startswith("WEBVTT")
        ]
        if "-->" in block and spoken:
            cues.append(" ".join(spoken))
        if len(cues) == PREVIEW_CUES:
            break
    return cues


def _summary(store: MediaStore, key: str) -> str:
    """The summary draft as plain text (the page never renders it as Markdown or HTML). Empty when there
    is none, or the file is unreadable or larger than the step could have written."""
    try:
        if not store.exists(key):
            return ""
        raw = store.read_bytes(key, max_bytes=MAX_SUMMARY_BYTES)
    except StorageError:
        return ""
    return raw.decode("utf-8", "replace").strip()


def read_extras(store: MediaStore, folder: str) -> dict[str, Any]:
    """`folder` is `courses/<course>/<lesson>` built from the lesson's own row, never from the request."""
    return {
        "chapters": _chapters(_json(store, f"{folder}/chapters.json")),
        "slides": _slides(_json(store, f"{folder}/slides.json"), folder),
        "captions_preview": _captions(store, f"{folder}/captions.en.vtt"),
        "summary": _summary(store, f"{folder}/summary.en.md"),
    }

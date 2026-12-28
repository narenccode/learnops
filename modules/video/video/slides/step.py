"""Find slide changes in 720p.mp4 and write slides.json with 320 px thumbnails (FR-V-07, B6.2).

One ffmpeg run keeps the first frame and every frame whose scene score passes the threshold, writes
each as a thumbnail, and reports its time through the showinfo filter. slides.json is written last,
so it never names a thumbnail that is not there. The threshold and the shortest gap are PROPOSED.
"""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from contracts import validate_slides

from video.slides import messages
from media_storage.base import MediaStore, StorageError
from video.transcode.limits import INPUT_LIMITS
from video.transcode.runner import Runner

VIDEO_FILE: Final = "720p.mp4"
INDEX_FILE: Final = "slides.json"
FOLDER: Final = "slides"
THUMB_WIDTH: Final = 320  # PRD B6.2
SCENE_THRESHOLD: Final = 0.3  # PROPOSED: 0..1, higher means fewer slides
# PROPOSED: a transition or animation is not many slides. Known limit: the first change is the one kept,
# so a slide corrected less than this long after it appears is missing. To check on real lecture slides.
MIN_GAP_SECONDS: Final = 2
MAX_BYTES: Final = 10_000_000  # one thumbnail or the index
TIME = re.compile(r"showinfo.*?pts_time:\s*(-?[0-9]+(?:\.[0-9]+)?)")


class StepError(Exception):
    """The step stopped; the message says why and what to do, and holds no path or ffmpeg text."""


def enabled(env: Mapping[str, str]) -> bool:
    value = env.get("FEATURE_SLIDE_INDEX", "").strip().lower()
    if value not in ("", "true", "false"):
        raise StepError(messages.BAD_FLAG)
    return value != "false"


def refuse_unready(store: MediaStore, lesson: str) -> None:
    if store.exists(f"{lesson}/lesson.json"):
        raise StepError(messages.LESSON_PUBLISHED)
    if not store.exists(f"{lesson}/{VIDEO_FILE}"):
        raise StepError(messages.NO_VIDEO)


def command(ffmpeg: str, video: Path, folder: Path, threshold: float) -> list[str]:
    select = f"select='eq(n,0)+gt(scene,{threshold})*gte(t-prev_selected_t,{MIN_GAP_SECONDS})'"
    return [
        ffmpeg, "-hide_banner", "-nostdin", "-v", "info", "-y", *INPUT_LIMITS,
        "-i", str(video), "-an",
        "-vf", f"{select},showinfo,scale={THUMB_WIDTH}:-2", "-fps_mode", "vfr",
        str(folder / "%03d.jpg"),
    ]  # fmt: skip


def _detect(
    runner: Runner, ffmpeg: str, video: Path, folder: Path, threshold: float
) -> dict[str, bytes]:
    """The new files, as names inside the lesson folder; slides.json is the last entry."""
    result = runner.run(command(ffmpeg, video, folder, threshold))
    times = [max(0.0, float(t)) for t in TIME.findall(result.stderr)]
    thumbs = sorted(folder.glob("*.jpg"), key=lambda p: int(p.stem))
    if result.returncode != 0 or not times or len(times) != len(thumbs):
        raise StepError(messages.DETECT_FAILED)
    index = [
        {"t": t, "thumb": f"{FOLDER}/{thumb.name}"}
        for t, thumb in zip(times, thumbs, strict=True)
    ]
    if not validate_slides(index).ok:
        raise StepError(messages.DETECT_FAILED)
    files = {f"{FOLDER}/{thumb.name}": thumb.read_bytes() for thumb in thumbs}
    files[INDEX_FILE] = (json.dumps(index, indent=2) + "\n").encode("utf-8")
    return files


def trash_folder(store: MediaStore, lesson: str, stamp: str) -> str:
    """An unused folder for this run's backup: the stamp is only to the second."""
    base = f".trash/{lesson}/slides.{stamp}"
    folder, number = base, 2
    while store.list_keys(folder):
        folder, number = f"{base}-{number}", number + 1
    return folder


def _old_names(store: MediaStore, lesson: str) -> list[str]:
    names = [
        k.removeprefix(f"{lesson}/") for k in store.list_keys(f"{lesson}/{FOLDER}")
    ]
    if store.exists(f"{lesson}/{INDEX_FILE}"):
        names.append(INDEX_FILE)  # last, so it is put back after its thumbnails
    return names


def publish(
    store: MediaStore, lesson: str, files: dict[str, bytes], stamp: str
) -> str | None:
    """Replace the old index and thumbnails. Returns where the old ones were copied, or None."""
    old = {
        n: store.read_bytes(f"{lesson}/{n}", MAX_BYTES)
        for n in _old_names(store, lesson)
    }
    kept = trash_folder(store, lesson, stamp) if old else None
    for name, data in old.items():
        store.put_bytes(f"{kept}/{name}", data)
    try:
        store.delete(f"{lesson}/{INDEX_FILE}")
        for name, data in files.items():
            store.put_bytes(f"{lesson}/{name}", data)
        for name in old.keys() - files.keys():
            store.delete(f"{lesson}/{name}")
    except StorageError:
        _put_back(store, lesson, files, old)
        raise StepError(messages.WRITE_FAILED) from None
    return kept


def _put_back(
    store: MediaStore, lesson: str, new: dict[str, bytes], old: dict[str, bytes]
) -> None:
    try:
        for name in new.keys() - old.keys():
            store.delete(f"{lesson}/{name}")
        for name, data in old.items():
            store.put_bytes(f"{lesson}/{name}", data)
    except StorageError:
        raise StepError(messages.ROLLBACK_FAILED) from None


def run(
    store: MediaStore,
    lesson: str,
    *,
    runner: Runner,
    ffmpeg: str,
    threshold: float,
    stamp: str,
) -> tuple[int, str | None]:
    """The number of slides and the backup folder (None on a first run)."""
    refuse_unready(store, lesson)
    with tempfile.TemporaryDirectory(prefix="slides-") as scratch:
        video, folder = Path(scratch) / "video.mp4", Path(scratch) / FOLDER
        folder.mkdir()
        store.get_file(f"{lesson}/{VIDEO_FILE}", video)
        files = _detect(runner, ffmpeg, video, folder, threshold)
        refuse_unready(store, lesson)  # published while ffmpeg was running
        kept = publish(store, lesson, files, stamp)
    return len(files) - 1, kept


def check(store: MediaStore, lesson: str) -> list[str]:
    """Read only: every problem with the index; [] when it is valid."""
    key = f"{lesson}/{INDEX_FILE}"
    if not store.exists(key):
        return [messages.CHECK_MISSING]
    try:
        index: Any = json.loads(store.read_bytes(key, MAX_BYTES))
    except ValueError:
        return [messages.CHECK_INVALID]
    if not validate_slides(index).ok:
        return [messages.CHECK_INVALID]
    return [
        messages.CHECK_NO_THUMB.format(thumb=slide["thumb"])
        for slide in index
        if not store.exists(f"{lesson}/{slide['thumb']}")
    ]

"""Read a lesson's manifest and files into what the player needs (FR-X-02, design 3.1).

Only the served lesson folder is read, never `.pending/`. The manifest and the `main` video are
required. Anything else that is missing or invalid is left out, so the lesson still plays.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Mapping
from typing import Any, Final, Literal
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel

from contracts.lesson_files import (
    CONTRACTS_DIR,
    check_within_duration,
    cue_is_required,
    readable_cues,
    validate_chapters,
    validate_cues,
    validate_slides,
)
from contracts.report import ValidationReport
from model_interface.transcript import time_errors
from model_interface.validation import b5_validator, first_problem
from media_storage.base import MediaStore, StorageError

MAX_BYTES: Final = 2_000_000
# Word times make a long lecture's transcript much larger than the other files.
MAX_TRANSCRIPT_BYTES: Final = 20_000_000
# The roles the player plays; a reader ignores the others (B6.3).
ROLES: Final = ("main", "main-low", "camera", "screen")

Sign = Callable[[str], str]


class Unplayable(Exception):
    """The lesson has no usable manifest or main video. Holds no file content."""


class Track(BaseModel):
    role: str
    url: str
    height: int | None = None


class Caption(BaseModel):
    lang: str
    url: str


class Chapter(BaseModel):
    start: float
    end: float
    title: str


class Slide(BaseModel):
    t: float
    url: str
    text: str | None = None


class Cue(BaseModel):
    t: float
    type: str
    ref: str
    label: str
    required: bool
    url: str | None = None  # an image cue's picture, or an allowed page of a url cue


class Player(BaseModel):
    title: str
    duration_s: float
    mode: Literal["dual", "single"]
    approved: bool  # false: the page labels the lesson a draft (C-09)
    poster: str | None
    tracks: list[Track]
    captions: list[Caption]
    chapters: list[Chapter]
    slides: list[Slide]
    cues: list[Cue]
    urls_expire_at: str | None = (
        None  # plain addresses do not expire (FR-X-11 comes later)
    )


@functools.cache
def _manifest_validator() -> Draft202012Validator:
    schema = json.loads(
        (CONTRACTS_DIR / "lesson-manifest.v1.schema.json").read_text(encoding="utf-8")
    )
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _json(store: MediaStore, key: str, max_bytes: int = MAX_BYTES) -> Any:
    """The file's JSON, or None when it is missing, too large or not JSON."""
    try:
        if not store.exists(key):
            return None
        return json.loads(store.read_bytes(key, max_bytes=max_bytes))
    except (StorageError, ValueError, RecursionError):
        return None


def _exists(store: MediaStore, key: str) -> bool:
    try:
        return store.exists(key)
    except StorageError:
        return False


def _listed(
    store: MediaStore,
    key: str,
    validate: Callable[[object], ValidationReport],
    duration_s: float,
    kind: Literal["chapters", "slides", "cues"],
) -> list[dict[str, Any]]:
    """An optional list file, or [] when it breaks its contract or runs past the lesson's end."""
    document = _json(store, key)
    if document is None or not validate(document).ok:
        return []
    if not check_within_duration(duration_s, **{kind: document}).ok:
        return []
    return list(document)


class Segment(BaseModel):
    start: float
    end: float
    text: str


def read_transcript(store: MediaStore, folder: str) -> list[Segment]:
    """The lesson's segments without their word times; [] when there is no usable transcript (B5.4)."""
    manifest = _json(store, f"{folder}/lesson.json")
    if manifest is None or not _manifest_validator().is_valid(manifest):
        return []
    name = manifest.get("transcript")
    if name is None:
        return []
    document = _json(store, f"{folder}/{name}", MAX_TRANSCRIPT_BYTES)
    if document is None or first_problem(b5_validator(), document):
        return []
    if "segments" not in document or time_errors(document):
        return []
    return [Segment.model_validate(s) for s in document["segments"]]


def activity_hosts(env: Mapping[str, str]) -> frozenset[str]:
    """PLAYER_ACTIVITY_HOSTS: the host names a `url` cue may be framed from."""
    words = env.get("PLAYER_ACTIVITY_HOSTS", "").lower().split()
    return frozenset(
        w for w in words if re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", w)
    )


def _allowed_page(ref: str, hosts: frozenset[str]) -> str | None:
    """The address itself when it is a plain https address of an allowed host."""
    try:
        parts = urlsplit(ref)
        # The whole authority, so no user name or other port slips past the allow-list.
        ok = parts.scheme == "https" and parts.netloc.lower() in hosts
    except ValueError:
        return None
    return ref if ok else None


def build_player(
    store: MediaStore,
    folder: str,
    *,
    sign: Sign,
    approved: bool,
    hosts: frozenset[str] = frozenset(),
) -> Player:
    """`folder` is `courses/<course>/<lesson>` from the lesson's own row, never from a request."""
    manifest = _json(store, f"{folder}/lesson.json")
    if manifest is None or not _manifest_validator().is_valid(manifest):
        raise Unplayable

    def url(relative: str) -> str:
        return sign(f"{folder}/{relative}")

    tracks = [
        Track(role=t["role"], url=url(t["file"]), height=t.get("height"))
        for t in manifest["tracks"]
        if t["role"] in ROLES and _exists(store, f"{folder}/{t['file']}")
    ]
    have = {track.role for track in tracks}
    if "main" not in have:
        raise Unplayable

    duration_s = manifest["duration_s"]

    def listed(
        kind: Literal["chapters", "slides", "cues"],
        validate: Callable[[object], ValidationReport],
    ) -> list[dict[str, Any]]:
        name = manifest.get(kind)
        if name is None:
            return []
        return _listed(store, f"{folder}/{name}", validate, duration_s, kind)

    return Player(
        title=manifest["title"],
        duration_s=duration_s,
        mode="dual" if {"camera", "screen"} <= have else "single",
        approved=approved,
        poster=url("poster.jpg") if _exists(store, f"{folder}/poster.jpg") else None,
        tracks=tracks,
        captions=[
            Caption(lang=c["lang"], url=url(c["file"]))
            for c in manifest["captions"]
            if _exists(store, f"{folder}/{c['file']}")
        ],
        chapters=[
            Chapter.model_validate(c) for c in listed("chapters", validate_chapters)
        ],
        slides=[
            Slide(t=s["t"], url=url(s["thumb"]), text=s.get("text"))
            for s in listed("slides", validate_slides)
            if _exists(store, f"{folder}/{s['thumb']}")
        ],
        cues=[
            Cue(
                t=c["t"],
                type=c["type"],
                ref=c["ref"],
                label=c["label"],
                required=cue_is_required(c),
                url=url(c["ref"])
                if c["type"] == "image"
                else _allowed_page(c["ref"], hosts)
                if c["type"] == "url"
                else None,
            )
            for c in readable_cues(listed("cues", validate_cues))
            # An image cue with no picture has nothing to show, so it must not pause the lecture.
            if c["type"] != "image" or _exists(store, f"{folder}/{c['ref']}")
        ],
    )

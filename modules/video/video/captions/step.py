"""The captions step (FR-V-04): 720p.mp4 -> audio (ffmpeg) -> transcript (B5.4) -> two files.

Order of work, so that a partial result is never written:
1. Refuse a published lesson (lesson.json exists) and a lesson without 720p.mp4.
2. In a scratch folder: copy the video, check it has sound (ffprobe), take out 16 kHz mono audio,
   transcribe it. The scratch folder, audio included, is always deleted afterwards.
3. Build both files in memory and check the transcript against the B5 schema.
4. Copy any old files to .trash/<lesson>/, then overwrite. If the second write fails, the old
   content is put back (or the new first file deleted), so both files stay as they were.

Run for real on the lab on 19 Dec 2026 on a generated tone video (decision 0031, "Gate 2 results"); the words'
accuracy and long lessons are not verified. The tests use fakes.
"""

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from model_interface import Transcript, transcribe
from model_interface.transcript import time_errors
from model_interface.validation import b5_validator, first_problem

from video.captions import messages
from video.captions.vtt import to_vtt
from media_storage.base import MediaStore, StorageError
from video.transcode.limits import INPUT_LIMITS
from video.transcode.probe import probe
from video.transcode.runner import Runner
from video.transcode.settings import FfmpegSettings

VIDEO = "720p.mp4"
TRANSCRIPT = "transcript.en.json"
CAPTIONS = "captions.en.vtt"
MANIFEST = "lesson.json"
# A transcript with word timings is about 60 bytes a word; this covers many hours of speech.
READ_LIMIT = 64 * 1024 * 1024
AUDIO_RATE = "16000"  # 16 kHz mono: the usual input of Whisper-family engines

Speech = Callable[[Path], Transcript]


class CaptionsError(Exception):
    """A refusal or failure whose text is safe to show: no path, command or spoken words."""


@dataclass(frozen=True)
class Outcome:
    cues: int
    no_speech: bool
    trashed: list[str] = field(default_factory=list)


def key(lesson: str, name: str) -> str:
    return f"{lesson}/{name}"


def trash_key(lesson: str, name: str, stamp: str) -> str:
    stem, _, suffix = name.rpartition(".")
    return f".trash/{lesson}/{stem}.{stamp}.{suffix}"


def utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def free_stamp(store: MediaStore, lesson: str, stamp: str) -> str:
    """A stamp under which no backup exists yet: the time is only to the second, and a second re-run
    inside it must not overwrite the first. Both files get the same one, so they stay a pair."""
    free, number = stamp, 2
    while any(
        store.exists(trash_key(lesson, name, free)) for name in (TRANSCRIPT, CAPTIONS)
    ):
        free, number = f"{stamp}-{number}", number + 1
    return free


def refuse_unready(store: MediaStore, lesson: str) -> None:
    if store.exists(key(lesson, MANIFEST)):
        raise CaptionsError(messages.PUBLISHED)
    if not store.exists(key(lesson, VIDEO)):
        raise CaptionsError(messages.NO_VIDEO)


def audio_command(ffmpeg: str, video: Path, audio: Path) -> list[str]:
    return [
        ffmpeg, "-nostdin", "-v", "error", "-y", *INPUT_LIMITS, "-i", str(video),
        "-vn", "-ac", "1", "-ar", AUDIO_RATE, "-c:a", "pcm_s16le", str(audio),
    ]  # fmt: skip


def default_speech(audio: Path) -> Transcript:
    return transcribe(audio, language="en")


def _transcribe_video(
    store: MediaStore, lesson: str, runner: Runner, settings: FfmpegSettings,
    speech: Speech, scratch_dir: Path | None,
) -> Transcript:  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="captions-", dir=scratch_dir) as folder:
        video, audio = Path(folder) / "video.mp4", Path(folder) / "audio.wav"
        store.get_file(key(lesson, VIDEO), video)
        if probe(runner, settings.ffprobe, video).audio_codec is None:
            raise CaptionsError(messages.NO_SOUND)
        result = runner.run(audio_command(settings.ffmpeg, video, audio))
        if result.returncode != 0 or not audio.is_file() or audio.stat().st_size == 0:
            raise CaptionsError(messages.AUDIO_FAILED)
        return speech(audio)


def _files(transcript: Transcript) -> dict[str, bytes]:
    document = transcript.as_dict()
    if first_problem(b5_validator(), document) or time_errors(document):
        raise CaptionsError(messages.TRANSCRIPT_INVALID)
    text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    return {
        TRANSCRIPT: text.encode("utf-8"),
        CAPTIONS: to_vtt(document).encode("utf-8"),
    }


def _write(
    store: MediaStore, lesson: str, files: dict[str, bytes], stamp: str
) -> list[str]:
    old = {
        name: store.read_bytes(key(lesson, name), READ_LIMIT)
        for name in files
        if store.exists(key(lesson, name))
    }
    # Copies first: if this fails, nothing in the lesson folder has been touched.
    trashed = []
    stamp = free_stamp(store, lesson, stamp)
    for name, data in old.items():
        store.put_bytes(trash_key(lesson, name, stamp), data)
        trashed.append(trash_key(lesson, name, stamp))
    written: list[str] = []
    try:
        for name, data in files.items():
            store.put_bytes(key(lesson, name), data)
            written.append(name)
    except StorageError:
        _put_back(store, lesson, written, old)
        raise CaptionsError(messages.WRITE_FAILED) from None
    return trashed


def _put_back(
    store: MediaStore, lesson: str, written: list[str], old: dict[str, bytes]
) -> None:
    try:
        for name in written:
            if name in old:
                store.put_bytes(key(lesson, name), old[name])
            else:
                store.delete(key(lesson, name))
    except StorageError:
        raise CaptionsError(messages.ROLLBACK_FAILED) from None


def run(
    store: MediaStore,
    lesson: str,
    *,
    runner: Runner,
    settings: FfmpegSettings,
    speech: Speech = default_speech,
    scratch_dir: Path | None = None,
    stamp: str | None = None,
) -> Outcome:
    refuse_unready(store, lesson)
    transcript = _transcribe_video(store, lesson, runner, settings, speech, scratch_dir)
    files = _files(transcript)
    refuse_unready(
        store, lesson
    )  # published while speech was running: still never overwritten
    trashed = _write(store, lesson, files, stamp or utc_stamp())
    cues = files[CAPTIONS].count(b" --> ")
    return Outcome(cues=cues, no_speech=cues == 0, trashed=trashed)

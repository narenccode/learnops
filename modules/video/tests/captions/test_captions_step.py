"""FR-V-04: video -> audio (fake ffmpeg) -> transcript (fake speech) -> two files, never a partial result.

NOT VERIFIED with a real ffmpeg or a real speech service.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from model_interface import InMemoryCallLogger, InvalidOutput, transcribe
from model_interface.errors import ProviderUnavailable
from model_interface.speech_providers import FakeSpeechProvider
from model_interface.validation import b5_validator
from video.captions import messages, step
from video.captions.step import CaptionsError
from media_storage.base import StorageError
from media_storage.local import LocalStore
from video.transcode.errors import TranscodeError
from video.transcode.settings import FfmpegSettings

from captions_helpers import LESSON, reply, segment
from fake_ffmpeg import FakeRunner, probe_json

SETTINGS = FfmpegSettings("ffmpeg", "ffprobe", 7200)
SEGMENTS = [segment(0.0, 2.4, "Welcome to week one.")]


def speech_with(fake: FakeSpeechProvider, logger: InMemoryCallLogger) -> Any:
    return lambda audio: transcribe(audio, language="en", provider=fake, logger=logger)


def run(store: LocalStore, runner: FakeRunner, fake: FakeSpeechProvider, tmp_path: Path,
        logger: InMemoryCallLogger) -> step.Outcome:  # fmt: skip
    return step.run(
        store, LESSON, runner=runner, settings=SETTINGS,
        speech=speech_with(fake, logger), scratch_dir=tmp_path / "scratch", stamp="20261207T120000Z",
    )  # fmt: skip


def read(store: LocalStore, name: str) -> bytes:
    return store.read_bytes(f"{LESSON}/{name}")


@pytest.fixture
def scratch(tmp_path: Path) -> Path:
    (tmp_path / "scratch").mkdir()
    return tmp_path / "scratch"


def test_writes_a_valid_transcript_and_captions(store: LocalStore, runner: FakeRunner,
        tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    fake = FakeSpeechProvider([reply(SEGMENTS)])
    outcome = run(store, runner, fake, tmp_path, test_run)
    transcript = json.loads(read(store, "transcript.en.json"))
    assert b5_validator().is_valid(transcript)
    assert transcript["segments"] == SEGMENTS
    assert read(store, "captions.en.vtt").decode().startswith("WEBVTT\n\n00:00:00.000")
    assert (outcome.cues, outcome.no_speech, outcome.trashed) == (1, False, [])
    assert fake.languages == ["en"]
    assert list(scratch.iterdir()) == []  # video copy and audio are gone


def test_the_audio_command_is_an_argument_list_with_the_output_last(store: LocalStore,
        runner: FakeRunner, tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    run(store, runner, FakeSpeechProvider([reply(SEGMENTS)]), tmp_path, test_run)
    [command] = runner.encodes()
    assert command[0] == "ffmpeg" and "-vn" in command
    assert command[command.index("-ar") + 1] == "16000"
    assert command[command.index("-ac") + 1] == "1"
    assert Path(command[-1]).name == "audio.wav"


def test_a_video_without_sound_is_refused_before_speech(store: LocalStore,
        silent_runner: FakeRunner, tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    fake = FakeSpeechProvider()
    with pytest.raises(CaptionsError, match="no sound track"):
        run(store, silent_runner, fake, tmp_path, test_run)
    assert fake.calls == 0 and silent_runner.encodes() == []
    assert not store.exists(f"{LESSON}/captions.en.vtt")
    assert list(scratch.iterdir()) == []


def test_silent_audio_writes_an_empty_transcript_and_header_only(store: LocalStore,
        runner: FakeRunner, tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    outcome = run(store, runner, FakeSpeechProvider([reply([])]), tmp_path, test_run)
    assert outcome.no_speech
    assert json.loads(read(store, "transcript.en.json"))["segments"] == []
    assert read(store, "captions.en.vtt") == b"WEBVTT\n"


@pytest.mark.parametrize(
    "runner_kwargs",
    [{"fail_on": "audio.wav"}, {"write_empty": True}],
    ids=["fails", "empty"],
)
def test_an_ffmpeg_failure_writes_nothing_and_shows_no_path(store: LocalStore,
        runner_kwargs: dict[str, Any], tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    broken = FakeRunner({"video.mp4": probe_json()}, **runner_kwargs)
    with pytest.raises(CaptionsError) as error:
        run(store, broken, FakeSpeechProvider(), tmp_path, test_run)
    assert str(error.value) == messages.AUDIO_FAILED
    assert not store.exists(f"{LESSON}/transcript.en.json")
    assert list(scratch.iterdir()) == []


@pytest.mark.parametrize(
    "fake",
    [
        FakeSpeechProvider(
            [reply([{"start": 2, "end": 1, "text": "x", "words": []}])] * 2
        ),
        FakeSpeechProvider(fail_with=ProviderUnavailable("down")),
    ],
    ids=["invalid-output", "unavailable"],
)
def test_a_speech_failure_keeps_the_old_files(store: LocalStore, runner: FakeRunner,
        fake: FakeSpeechProvider, tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    store.put_bytes(f"{LESSON}/transcript.en.json", b"old transcript")
    store.put_bytes(f"{LESSON}/captions.en.vtt", b"old captions")
    with pytest.raises((InvalidOutput, ProviderUnavailable)):
        run(store, runner, fake, tmp_path, test_run)
    assert read(store, "transcript.en.json") == b"old transcript"
    assert read(store, "captions.en.vtt") == b"old captions"
    assert store.list_keys(".trash") == []
    assert list(scratch.iterdir()) == []


def test_a_rerun_copies_the_old_files_to_trash_then_overwrites(store: LocalStore,
        runner: FakeRunner, tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    store.put_bytes(f"{LESSON}/transcript.en.json", b"old transcript")
    store.put_bytes(f"{LESSON}/captions.en.vtt", b"old captions")
    outcome = run(
        store, runner, FakeSpeechProvider([reply(SEGMENTS)]), tmp_path, test_run
    )
    trash = f".trash/{LESSON}"
    assert outcome.trashed == [
        f"{trash}/transcript.en.20261207T120000Z.json",
        f"{trash}/captions.en.20261207T120000Z.vtt",
    ]
    assert store.read_bytes(outcome.trashed[0]) == b"old transcript"
    assert store.read_bytes(outcome.trashed[1]) == b"old captions"
    assert read(store, "captions.en.vtt").startswith(b"WEBVTT")


def test_two_reruns_in_the_same_second_keep_both_backups(store: LocalStore,
        runner: FakeRunner, tmp_path: Path, scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    store.put_bytes(f"{LESSON}/transcript.en.json", b"old transcript")
    store.put_bytes(f"{LESSON}/captions.en.vtt", b"old captions")
    first = run(
        store, runner, FakeSpeechProvider([reply(SEGMENTS)]), tmp_path, test_run
    )
    second = run(
        store, runner, FakeSpeechProvider([reply(SEGMENTS)]), tmp_path, test_run
    )
    assert store.read_bytes(first.trashed[0]) == b"old transcript"
    assert store.read_bytes(first.trashed[1]) == b"old captions"
    trash = f".trash/{LESSON}"
    assert second.trashed == [
        f"{trash}/transcript.en.20261207T120000Z-2.json",
        f"{trash}/captions.en.20261207T120000Z-2.vtt",
    ]


class FailingSecondWrite(LocalStore):
    """Fails when the captions file is written, after the transcript was already replaced."""

    def put_bytes(self, key: str, data: bytes) -> None:
        if key == f"{LESSON}/captions.en.vtt" and data.startswith(b"WEBVTT"):
            raise StorageError("disk full")
        super().put_bytes(key, data)


@pytest.mark.parametrize("had_old_files", [True, False])
def test_a_failed_second_write_puts_everything_back(tmp_path: Path, runner: FakeRunner,
        scratch: Path, had_old_files: bool, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    store = FailingSecondWrite(tmp_path / "media")
    store.put_bytes(f"{LESSON}/720p.mp4", b"fake-video")
    if had_old_files:
        store.put_bytes(f"{LESSON}/transcript.en.json", b"old transcript")
        store.put_bytes(f"{LESSON}/captions.en.vtt", b"old captions")
    with pytest.raises(CaptionsError, match="no file was changed"):
        run(store, runner, FakeSpeechProvider([reply(SEGMENTS)]), tmp_path, test_run)
    if had_old_files:
        assert read(store, "transcript.en.json") == b"old transcript"
        assert read(store, "captions.en.vtt") == b"old captions"
    else:
        assert not store.exists(f"{LESSON}/transcript.en.json")


def test_a_published_lesson_is_refused(store: LocalStore, runner: FakeRunner, tmp_path: Path,
        scratch: Path, test_run: InMemoryCallLogger) -> None:  # fmt: skip
    store.put_bytes(f"{LESSON}/lesson.json", b"{}")
    fake = FakeSpeechProvider()
    with pytest.raises(CaptionsError, match="published"):
        run(store, runner, fake, tmp_path, test_run)
    assert runner.commands == [] and fake.calls == 0


def test_a_missing_video_is_refused(tmp_path: Path, runner: FakeRunner, scratch: Path,
        test_run: InMemoryCallLogger) -> None:  # fmt: skip
    with pytest.raises(CaptionsError, match="720p.mp4"):
        run(
            LocalStore(tmp_path / "media"),
            runner,
            FakeSpeechProvider(),
            tmp_path,
            test_run,
        )


def test_ffmpeg_settings_come_from_the_environment() -> None:
    assert FfmpegSettings.from_env({}) == FfmpegSettings("ffmpeg", "ffprobe", 7200)
    env = {"FFMPEG_PATH": "/opt/ff/ffmpeg", "FFPROBE_PATH": "/opt/ff/ffprobe",
           "FFMPEG_TIMEOUT_SECONDS": "60"}  # fmt: skip
    assert FfmpegSettings.from_env(env) == FfmpegSettings(
        "/opt/ff/ffmpeg", "/opt/ff/ffprobe", 60
    )
    for bad in ("0", "-5", "soon", "1.5"):
        with pytest.raises(TranscodeError, match="FFMPEG_TIMEOUT_SECONDS"):
            FfmpegSettings.from_env({"FFMPEG_TIMEOUT_SECONDS": bad})

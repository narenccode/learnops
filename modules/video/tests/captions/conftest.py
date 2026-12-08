"""Shared fixtures for the captions step (FR-V-04): a local media store, a fake ffmpeg and fake speech.

Everything here is NOT VERIFIED against a real ffmpeg or a real speech service.
No `__init__.py` here: a package named `tests` would clash with other modules' test folders.
"""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
# The module, libs/ (model_interface, media_paths) and the fake runner, as tests/storage does.
for folder in (HERE.parents[1], HERE.parents[3] / "libs", HERE.parent / "transcode"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from model_interface import InMemoryCallLogger, configure_call_logger  # noqa: E402
from model_interface.call_log import reset_call_logger  # noqa: E402
from video.storage.local import LocalStore  # noqa: E402

from captions_helpers import LESSON  # noqa: E402
from fake_ffmpeg import FakeRunner, probe_json  # noqa: E402


@pytest.fixture(autouse=True)
def test_run(monkeypatch: pytest.MonkeyPatch) -> Iterator[InMemoryCallLogger]:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_ALLOW_FAKE", "true")
    monkeypatch.setenv("SPEECH_PROVIDER", "fake")
    logger = InMemoryCallLogger()
    configure_call_logger(logger)
    yield logger
    reset_call_logger()


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    media = LocalStore(tmp_path / "media")
    media.put_bytes(f"{LESSON}/720p.mp4", b"fake-video")
    return media


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner({"video.mp4": probe_json(audio="aac")})


@pytest.fixture
def silent_runner() -> FakeRunner:
    return FakeRunner({"video.mp4": probe_json(audio=None)})

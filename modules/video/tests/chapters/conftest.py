"""Put libs/ on the path and start every chapters test from a clean model interface.

The fake provider reads only the real process environment, so the settings are set with
monkeypatch. This folder deliberately has no `__init__.py`, like the other Video test folders.
"""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
for extra in (REPO / "modules" / "video", REPO / "libs"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from model_interface.call_log import reset_call_logger  # noqa: E402
from model_interface.providers import reset_provider  # noqa: E402

from video.storage.local import LocalStore  # noqa: E402


@pytest.fixture(autouse=True)
def fake_model(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LEARNOPS_ENV", "test")
    monkeypatch.setenv("MODEL_ALLOW_FAKE", "true")
    monkeypatch.setenv("MODEL_PROVIDER", "fake")
    reset_provider()
    reset_call_logger()
    yield
    reset_provider()
    reset_call_logger()


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    return LocalStore(tmp_path / "media")

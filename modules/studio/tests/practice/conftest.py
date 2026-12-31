"""Put libs/ on the path and start every practice test from a clean, switched-on model interface.

No `__init__.py` here, like the other test folders. Nothing in this folder calls a real model: the
fake provider answers with what each test gives it (PRD B5; root rule 6).
"""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
for extra in (REPO / "modules" / "studio", REPO / "libs"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from model_interface.call_log import reset_call_logger  # noqa: E402
from model_interface.providers import reset_provider  # noqa: E402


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

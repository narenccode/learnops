"""Put the module, libs/ and the shared fake runner on the path. No `__init__.py` here."""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parents[1], HERE.parents[3] / "libs", HERE.parent / "transcode"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from media_storage.local import LocalStore  # noqa: E402


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    media = LocalStore(tmp_path / "media")
    media.put_bytes("courses/intro/01-basics/01-welcome/720p.mp4", b"fake-video")
    return media

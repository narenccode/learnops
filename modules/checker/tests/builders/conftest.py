"""Puts the checker package and the shared libraries on the import path (no installable package
yet)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]

for extra in (REPO_ROOT / "modules" / "checker", REPO_ROOT / "libs"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

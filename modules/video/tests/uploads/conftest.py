"""Put `video` on the path when pytest runs from the repository root."""

import sys
from pathlib import Path

MODULE_ROOT = str(Path(__file__).resolve().parents[2])
if MODULE_ROOT not in sys.path:
    sys.path.insert(0, MODULE_ROOT)

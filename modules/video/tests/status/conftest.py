"""Put `video` and the shared libraries on the path when pytest runs from the repository root."""

import sys
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parents[2]
for folder in (MODULE_ROOT, MODULE_ROOT.parents[1] / "libs"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

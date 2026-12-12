"""Put the `video` package on the path when pytest runs from the repository root (no `__init__.py`
here: a package named `tests` would clash with other modules' test folders)."""

import sys
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parents[2]
LIBS = MODULE_ROOT.parents[1] / "libs"
for folder in (MODULE_ROOT, LIBS):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

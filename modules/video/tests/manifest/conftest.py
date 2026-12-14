"""Put the module, libs/ and the shared fake runner on the path. No `__init__.py` here."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (HERE.parents[1], HERE.parents[3] / "libs", HERE.parent / "transcode"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

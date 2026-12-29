"""Put libs/ on the path for the checkpoint download tests. This folder deliberately has no `__init__.py`,
like the other Video test folders."""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for extra in (REPO / "modules" / "video", REPO / "libs"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

"""Make the `video` package and `media_paths` (libs/) importable when pytest runs from the repository root.

There is no installable package yet, so the module folder and `libs` are put on the path here, as
modules/video/demo/tests does. This folder deliberately has no `__init__.py`.
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for extra in (REPO / "modules" / "video", REPO / "libs"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

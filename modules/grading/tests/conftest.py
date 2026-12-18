"""Make the `grading` package and the shared libraries importable when pytest runs from the
repository root.

There is no installable package yet, so the module folder and libs/ are put on the path here, as
modules/video/tests/chapters does. This folder deliberately has no `__init__.py`: a package named
`tests` would clash with the `tests` folders of other modules.
"""

import sys
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parents[1]
LIBS = Path(__file__).resolve().parents[3] / "libs"
for extra in (MODULE_ROOT, LIBS):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

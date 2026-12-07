"""Make the `video` package and the fake runner importable when pytest runs from the repository root.

No `__init__.py` here: a package named `tests` would clash with other modules' test folders.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parents[1]
for folder in (MODULE_ROOT, HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

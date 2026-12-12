"""Make the `studio` package importable when pytest runs from the repository root.

There is no installable package yet (the skeleton is run from source and from the Docker image), so
the module folder is put on the path here, as modules/video/demo/tests does.
"""

import sys
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parents[1]
# The shared libraries (libs/contracts validates a package, libs/db_migrate runs the migrations).
LIBS = MODULE_ROOT.parents[1] / "libs"
for folder in (MODULE_ROOT, LIBS):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

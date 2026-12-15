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

# The database fixtures of the migration tests, for the tests that store packages. They are imported
# here, not into each test module, so a test parameter named `db` does not shadow an import.
from test_studio_migration import db, empty  # noqa: E402, F401
from test_studio_migration import course as _make_course  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture
def course():  # type: ignore[no-untyped-def]
    """`course(db, number)` adds a course link and returns its id."""
    return _make_course

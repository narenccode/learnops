"""Reverse import: a Moodle backup (`.mbz`) back to a course package (FR-S-08; PRD C1.7; design section 8).

`import_mbz` is a library call: it reads a backup and returns the files of a B1 package and a report
of everything it left out, changed or could not say. It writes nothing, and it never reads learner
data. The command `studio import-mbz` and the upload route come in later slices over this call.
That a real Moodle 5.3 export reads the same way, and that the course rebuilt from the result is
equivalent (module rule 8), is shown only by the harness in the lab, never by this module.
"""

from __future__ import annotations

from .archive import (
    DEFAULT_MAX_ENTRIES,
    DEFAULT_MAX_UNPACKED_BYTES,
    Limits,
    ReverseRefused,
)
from .importer import (
    DEFAULT_PROTECTED,
    ImportReport,
    ImportResult,
    ReportItem,
    import_mbz,
)

__all__ = [
    "DEFAULT_MAX_ENTRIES",
    "DEFAULT_MAX_UNPACKED_BYTES",
    "DEFAULT_PROTECTED",
    "ImportReport",
    "ImportResult",
    "Limits",
    "ReportItem",
    "ReverseRefused",
    "import_mbz",
]

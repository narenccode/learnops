from typing import Final

BAD_OPTIONS: Final = "Those options were not understood. Run with --help to see them."
NO_DATABASE: Final = "Set VIDEO_DATABASE_URL to the restored database, then run again."
FAILED: Final = "The check could not run ({kind}). Check the database and storage settings, then run again."
RAW_MISSING: Final = "{key}: the raw upload is missing."
PROBLEM: Final = "{folder}: {problem}"
FOUND: Final = (
    "{count} problem(s). Put the media of the same backup back, then run again."
)
OK: Final = (
    "Checked {raw} raw upload(s) and {lessons} ready lesson(s): nothing is missing."
)

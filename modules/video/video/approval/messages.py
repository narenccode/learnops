"""User-facing strings of approval (PRD UI-05)."""

NOT_FOUND = "That lesson is not in this course. Go back to the lesson list."
NOT_READY = "This lesson is not ready yet. Wait until processing has finished."
ALREADY = (
    "This lesson is already approved and no newer version is waiting. Reload the page."
)
NOTHING_WAITING = "No newer version is waiting for this lesson. Reload the page."
FILES_MISSING = (
    "The newer version's files are not all there, so nothing was changed. Discard it and "
    "process the lesson again."
)
NOT_RESTORED = (
    "Approval failed and these files could not be put back: {files}. Ask the administrator to "
    "restore them from .trash/replaced/ before anyone approves this lesson again."
)

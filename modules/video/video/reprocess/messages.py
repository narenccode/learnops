"""User-facing strings of re-processing (PRD UI-05)."""

BAD_OPTIONS = "Those options were not understood. Run with --help to see them."
CONFIG_FAILED = "The --config file could not be read. It holds only true/false options."
NOT_A_LESSON = "Give the lesson as courses/<course>/<module>/<lesson>."
NO_DATABASE = "VIDEO_DATABASE_URL is not set. Set it to the Video module's database."
NOT_FOUND = "No such lesson. Check the folder name."
NOT_READY = "That lesson is not ready, so it cannot be processed again. Retry it from the status page."
BUSY = "That lesson already has a job waiting or running. Wait for it to finish."
NO_SOURCE = "The raw upload of that lesson is gone, so it cannot be processed again. Upload it again."
WOULD = "{folder} would be processed again as version {version}."
QUEUED = "{folder} is queued to be processed again as version {version}."
UNDO = (
    "Undo before it runs: set the job's state to failed. After it: discard the waiting version "
    "of an approved lesson, or move a draft lesson's old folder back from .trash/."
)
FAILED = "Nothing was queued: an unexpected error ({kind}). Try again."

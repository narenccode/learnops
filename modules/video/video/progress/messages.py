"""Every line the `video.progress` command shows."""

FOUND = "{watched} watch records and {answers} cue answers would be deleted."
NOTHING = "Nothing is stored for this. Nothing to delete."
CONFIRM = (
    "Delete {watched} watch records and {answers} cue answers? This cannot be undone except from a "
    "database backup. Type yes to go on: "
)
NOT_CONFIRMED = "Nothing was deleted."
DONE = "Deleted {watched} watch records and {answers} cue answers."
ISSUER_NEEDED = (
    "Give --sub and --iss together: a sub names a person only at its own issuer."
)

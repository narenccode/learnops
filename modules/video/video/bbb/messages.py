"""Every user-facing string of the BigBlueButton intake (PRD UI-05)."""

NOT_ON = "BigBlueButton intake is off. Set FEATURE_BBB_INTAKE=true to turn it on."
BAD_OPTIONS = "Those options were not understood. Run with --help to see them."
BAD_SETTING = "{name} is missing or wrong. Set it as .env.example describes."
CONFIG_FAILED = "The --config file could not be read. It holds only true/false options."
NO_DATABASE = "VIDEO_DATABASE_URL is not set. Set it to the Video module's database."
UNREACHABLE = "BigBlueButton could not be read. It will be tried again; check BBB_URL and BBB_SECRET."
FAILED = "The intake stopped on an unexpected error ({kind}). Nothing half-done is queued; run it again."
DOWNLOAD_FAILED = (
    "Recording {record}: the video could not be fetched. The next run tries again."
)
BAD_ADDRESS = "Recording {record}: its video address is not on the BigBlueButton server, so it was left."
NO_VIDEO = "Recording {record}: no finished video format yet."
NO_COURSE = "Recording {record}: its course is not known here, so it was left."
NEW = "Recording {record}: would be added to {folder}."
ADDED = "Recording {record}: added to {folder} and queued."
DONE = "{added} recording(s) queued, {skipped} left."
GAVE_UP = (
    "Recording {record}: the video could not be fetched {tries} times, so it is given up on. "
    "Check the recording, then reset it as the README says."
)
SKIPPED_GIVEN_UP = (
    "Recording {record}: given up on after failed downloads, so it was left."
)
CHECK_GIVEN_UP = (
    "Given up on: {record} ({folder}). Reset it as the README says to try again."
)
CHECK_STUCK = (
    "Still uploading after {hours} hours: {record} ({folder}). If it is gone from BigBlueButton, "
    "remove it as the README says."
)
UNDO = "Undo: set the lesson's removed_at; the downloaded file is deleted by retention."
LAST_POLL = "Last successful poll: {when}."
NEVER_POLLED = "No successful poll yet."
WATCHING = "Polling BigBlueButton every {seconds} seconds. Stop with Ctrl+C."
RETRY_IN = "Trying again in {seconds} seconds."
BAD_SECONDS = "VIDEO_BBB_POLL_SECONDS must be a whole number from 30 to 86400."
FULL = (
    "Recording {record}: its cohort folder has no free lesson number, so it was left."
)

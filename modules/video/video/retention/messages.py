"""User-facing messages of the retention command (PRD UI-05)."""

BAD_OPTIONS = (
    "Those options were not understood. Run `python -m video.retention --help`."
)
CONFIG_FAILED = (
    "The --config file was refused. It must be a YAML mapping using only dry-run, check and lessons "
    "(true or false), each once. Fix the file, or leave out --config."
)
NO_DATABASE = (
    "VIDEO_DATABASE_URL is not set. Set it to the Video module's database address."
)
BAD_SETTING = "{name} must be a whole number of days, 1 or more."
LESSONS_OFF = (
    "Lesson removal is off. Set VIDEO_LESSON_MAX_AGE_DAYS to the age in days at which a lesson "
    "may be removed, or leave out --lessons."
)
STORE_FAILED = (
    "The media store could not be used. Check the storage settings and run it again."
)
UNEXPECTED = "Retention stopped ({error}). Check the database and storage settings and run it again."
AUDIT_FAILED = "A change could not be recorded, so it was not made. Check the database and run it again."
BY_HAND = (
    "Some files could not be moved back. Move everything under {source} back to {target} by hand, "
    "then check the database and the storage settings."
)

RAW_DUE = "raw files to delete: {folder} ({count})"
STALE_DUE = "abandoned upload to remove: {upload} of lesson {lesson}"
LESSON_DUE = "lesson old enough to remove: {folder}"
PURGE_DUE = "removed over 30 days ago, to delete for good: {folder}"
NOTHING_DUE = "Nothing is due."
NOT_CHANGED = "Nothing was changed. Run with --apply to carry this out."
DONE = (
    "Done: raw files of {raw} lesson(s), {stale} abandoned upload(s), {lessons} lesson(s) removed, "
    "{purged} removed lesson(s) deleted for good."
)
UNDO = (
    "Undo: a removed lesson comes back with `--restore <its folder>`. Deleted raw files can only come "
    "from a backup."
)
PUBLISHED_AREA = (
    "Skipped {name}: its file is in the published folders, which are never deleted."
)
CONFIRM = (
    "{count} lesson(s) will be removed. Snippets already pasted into Moodle for them stop playing "
    "until they are restored. Type yes to go on: "
)
NOT_CONFIRMED = "Not confirmed, so nothing was changed."
NOT_A_LESSON = "Give the lesson folder, such as courses/<course>/<module>/<lesson>."
NOT_REMOVED = (
    "No lesson with that folder can be restored: it was not removed, or it was removed more than "
    "30 days ago."
)
LEFT_OVER = "The change is saved, but some files could not be deleted. Delete them by hand under {folder}."
IN_THE_WAY = (
    "That folder already has files, so nothing was restored. Move them away first."
)
WOULD_RESTORE = "Would restore {folder} ({count} files). Nothing was changed."
RESTORED = "Restored {folder}. If it is still older than VIDEO_LESSON_MAX_AGE_DAYS, the next `--apply --lessons` removes it again."

# `python -m video.remove`
REMOVE_BAD_OPTIONS = (
    "Those options were not understood. Run `python -m video.remove --help`."
)
NO_LESSON = "No lesson with that folder was found. It may already be removed."
BUSY = "That lesson has a job waiting or running, so it was not removed. Try again when it has finished."
CAN_REMOVE = "{folder} can be removed ({count} files). Nothing was changed."
CONFIRM_REMOVE = (
    "Remove {folder}? Snippets already pasted into Moodle for it stop playing until it is restored. "
    "Type yes to go on: "
)
REMOVED_DONE = "Removed {folder}. Undo within 30 days: `python -m video.retention --restore {folder}`."
WATCH_OPTIONS = (
    "--watch runs --apply on a timer. It needs --apply and cannot be combined with --lessons, --check, "
    "--dry-run, --restore or a --config that turns one of them on. Removing lessons asks for a typed yes, "
    "so run it by hand."
)
BAD_INTERVAL = "RETENTION_INTERVAL_HOURS must be a whole number of hours from 1 to 168."
WATCHING = "Watching: --apply every {hours} hours until stopped. Stop it with docker compose stop."

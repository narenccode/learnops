"""Every user-facing string of the chapters step (PRD UI-05). Each says what happened and what to
do next. None of them ever holds transcript text or model output: that can hold personal data."""

LESSON_INVALID = (
    "The lesson must be a relative folder in the media store, such as "
    "courses/intro/01-basics/01-welcome, and not under .pending/ or .trash/. Nothing was read."
)
TRANSCRIPT_MISSING = "{key} was not found, so no chapters were made. Transcribe the lesson first (FR-V-04)."
TRANSCRIPT_UNREADABLE = (
    "{key} could not be read ({detail}), so no chapters were made and nothing was sent to the "
    "model. Check the storage settings (MEDIA_STORAGE) and the file, then run the step again."
)
TRANSCRIPT_INVALID = (
    "{key} is not a valid B5.4 transcript ({detail}), so no chapters were made and nothing was "
    "sent to the model. Transcribe the lesson again (FR-V-04)."
)
TRANSCRIPT_EMPTY = (
    "The video has no sound: {key} has no speech (no segment with text), so captions and "
    "chapters cannot be made from it and nothing was sent to the model. Upload a recording "
    "with sound."
)
LESSON_PUBLISHED = (
    "{key} exists, so this lesson is published and nothing was done: new AI chapters for a "
    "published lesson must wait for a mentor's approval, and that flow (.pending/) is not built "
    "yet. Nothing was sent to the model or written. Use --check to check its chapters.json."
)
NO_CHAPTERS = "The model's answer has no chapters."
NO_CHAPTERS_HINT = "Run the chapters step again."
CHAPTERS_BROKEN = (
    "The model's chapters broke the chapter rules twice ({codes}), so nothing was written. "
    "Run the step again later; if it keeps failing, report the prompt version {prompt_version}."
)
MODEL_FAILED = (
    "The model call failed ({error}), so nothing was written. {detail} "
    "Run the step again when the model service is available."
)
STORE_FAILED = (
    "The media store could not be used, so nothing new was written. "
    "Check the storage settings and run the step again."
)
CONFIG_FAILED = (
    "The --config file was refused: {detail}. Fix the file, or leave out --config."
)
CONFIG_UNKNOWN_KEY = (
    "it has an unknown key; use only lesson, duration-s, dry-run and check"
)
CONFIG_REPEATED_KEY = "it names the same key twice"
UNEXPECTED = (
    "The chapters step stopped on an unexpected error ({error}). Check the lesson with --check, "
    "then try again; if it repeats, report the error name."
)
CONFIG_BAD_VALUE = "'{key}' must be {expected}"
CONFIG_NOT_MAPPING = "it must be a YAML mapping of option names to values"
CONFIG_NOT_READABLE = "it could not be read as YAML"
NO_LESSON = (
    "Name the lesson folder, on the command line or as 'lesson' in the --config file."
)
BOTH_MODES = "Choose --dry-run or --check, not both. Nothing was done."
BAD_DURATION = "--duration-s must be a number of seconds of at least 0, such as 3600.5. Nothing was done."

DRY_RUN = (
    "Dry run: {count} segments with speech would be sent to the model (task {task}){condensed}; chapters "
    "must end by {limit} s ({limit_source}). The result would be written to {target}{replace}. "
    "Nothing was sent or written."
)
DRY_RUN_CONDENSED = (
    ", condensed from {full} segments to fit {budget} estimated tokens (first words of each block only; "
    "set by {variable})"
)
BAD_INPUT_TOKENS = (
    "{variable} is '{value}', which is not usable: it must be a whole number of tokens, {minimum} or more. "
    "Set it to a whole number, or leave it empty to use {default}."
)
DRY_RUN_REPLACE = "; the current file would first be copied to {trash}"
LIMIT_FROM_OPTION = "from --duration-s"
LIMIT_FROM_TRANSCRIPT = "the transcript's duration_s"
LIMIT_FROM_VIDEO = "the length of 720p.mp4"
WRITTEN = (
    "Wrote {target}: {count} chapters. AI draft, not reviewed by a mentor: a mentor must check "
    "it before learners rely on it (title editing and approval are not built yet)."
)
UNDO_FIRST = (
    "Undo: delete {target} (nothing else uses it until lesson.json is written)."
)
UNDO_REPLACED = "Undo: move {trash} back to {target}."

CHECK_OK = (
    "{target} is valid: {count} chapters, all ending by {limit} s ({limit_source})."
)
CHECK_OK_NO_LIMIT = (
    "{target} is valid: {count} chapters. Times against the video length were not checked: "
    "the transcript could not be read; pass --duration-s to check them."
)
CHECK_MISSING = "{target} does not exist. Run the chapters step for this lesson."
CHECK_NOT_JSON = "{target} is not JSON. Run the chapters step again."
CHECK_PROBLEM = "{target}: {message} {hint}"

# Title edits by a mentor (FR-V-05).
EDIT_NO_CHAPTERS = (
    "This lesson has no chapters yet. Wait for processing to finish, then edit them."
)
EDIT_BAD_FILE = "The stored chapters cannot be read. Process the lesson again."
EDIT_STORE_FAILED = "The media store could not be used, so the titles were not changed. Try again in a moment."
EDIT_BAD_TITLE = "Give every chapter a title of 1 to 200 ordinary characters."
EDIT_WRONG_COUNT = (
    "Send one title for each of the {count} chapters. Reload the page and try again."
)
EDIT_NOT_RECORDED = "The change could not be recorded, so the titles were not changed. Try again in a moment."
EDIT_RESTORE_BY_HAND = (
    "The change could not be recorded and the old titles could not be put back. Restore them by "
    "hand: copy {backup} over {target}."
)

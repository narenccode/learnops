"""Every user-facing string of the summary step (PRD UI-05). None holds transcript or model text."""

LESSON_INVALID = (
    "The lesson must be a relative folder in the media store, such as "
    "courses/intro/01-basics/01-welcome, and not under .pending/ or .trash/. Nothing was read."
)
NO_LESSON = (
    "Name the lesson folder, on the command line or as 'lesson' in the --config file."
)
LESSON_PUBLISHED = (
    "This lesson is published (it has lesson.json), so nothing was done: a new AI summary must "
    "wait for a mentor's approval, and that flow is not built yet."
)
TRANSCRIPT_BAD = (
    "transcript.en.json is missing or not a valid B5.4 transcript, so no summary was made and "
    "nothing was sent to the model. Transcribe the lesson again (FR-V-04)."
)
TRANSCRIPT_EMPTY = (
    "The transcript has no speech, so no summary was made and nothing was sent to the model. "
    "Check the recording and its transcription."
)
SWITCHED_OFF = "Summaries are switched off, so nothing was done. Set FEATURE_SUMMARIES=true to make one."
BAD_FLAG = "FEATURE_SUMMARIES must be true or false. Fix it and run the step again."
MODEL_FAILED = (
    "The model call failed ({error}), so nothing was written. {detail} "
    "Run the step again when the model service is available."
)
STORE_FAILED = (
    "The media store could not be used ({detail}), so nothing new was written. "
    "Check the storage settings and run the step again."
)
CONFIG_FAILED = (
    "The --config file was refused. It must be a YAML mapping using only lesson (text), dry-run "
    "and check (true or false), each once. Fix the file, or leave out --config."
)
UNEXPECTED = (
    "The summary step stopped on an unexpected error ({error}). Check the lesson with --check, "
    "then try again; if it repeats, report the error name."
)
BAD_OPTIONS = "The options were not understood. Run with --help to see them."
BOTH_MODES = "Choose --dry-run or --check, not both. Nothing was done."
DRY_RUN = (
    "Dry run: {count} segments with speech would be sent to the model (task {task}) and the "
    "answer written to {target}{replace}. Nothing was sent or written."
)
DRY_RUN_REPLACE = "; the current file would first be copied to {trash}"
WRITTEN = (
    "Wrote {target}. AI draft, not reviewed by a mentor: a mentor must check it before "
    "learners rely on it (approval is not built yet)."
)
UNDO_FIRST = "Undo: delete {target}."
UNDO_REPLACED = "Undo: move {trash} back to {target}."
CHECK_OK = "{target} is present and within the {limit}-character limit."
CHECK_MISSING = "{target} does not exist. Run the summary step for this lesson."
CHECK_BAD = (
    "{target} is empty, longer than {limit} characters, or not UTF-8 text. "
    "Run the summary step again."
)

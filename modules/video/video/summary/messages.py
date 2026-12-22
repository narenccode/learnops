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
    "The video has no sound: the transcript has no speech, so no summary was made and nothing "
    "was sent to the model. Upload a recording with sound."
)
SWITCHED_OFF = "Summaries are switched off, so nothing was done. Set FEATURE_SUMMARIES=true to make one."
BAD_FLAG = "FEATURE_SUMMARIES must be true or false. Fix it and run the step again."
NO_AUDIT = (
    "Nothing was done: every change needs an audit entry (OPS-06), and VIDEO_DATABASE_URL is not set. "
    "Set it to the Video module's database address, or use --dry-run or --check."
)
DATABASE_FAILED = (
    "The database could not be reached ({error}), so no audit entry can be recorded and nothing was "
    "done. Check VIDEO_DATABASE_URL and that the database is running."
)
AUDIT_FAILED = "No audit entry could be recorded, so nothing was written. {detail}"
NOT_RECORDED = (
    "The audit entry could not be saved, so the summary was not changed (it was put back). "
    "Check the database, then run the step again."
)
RESTORE_BY_HAND = (
    "The audit entry could not be saved and the earlier summary could not be put back. Restore it by "
    "hand: copy {backup} over {target}. Then check the database and the storage settings."
)
DELETE_BY_HAND = (
    "The audit entry could not be saved and the new summary could not be removed. Remove it by hand: "
    "delete {target}. Then check the database and the storage settings."
)
MODEL_FAILED = (
    "The model call failed ({error}), so nothing was written. {detail} "
    "Run the step again when the model service is available."
)
WROTE = "Wrote {target} (AI draft: a mentor must check it){replaced}."
REPLACED = "; the previous file is in {trash}"
ANSWER_UNSAFE = (
    "The model's answer held HTML, a link, an image or a web address, so nothing was written. "
    "Check the transcript for text aimed at the model, then try again."
)
STORE_FAILED = (
    "The media store could not be used, so nothing new was written. "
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
    "Dry run: a run would send {count} segments with speech to the model (task {task}){condensed} and write "
    "the answer to {target}{replace}. Nothing was sent or written."
)
DRY_RUN_CONDENSED = (
    ", condensed from {full} segments to fit {budget} estimated tokens (first words of each block only; "
    "set by {variable})"
)
DRY_RUN_REPLACE = "; the current file would first be copied to {trash}"
CHECK_OK = "{target} is present and within the {limit}-character limit."
CHECK_MISSING = "{target} does not exist. Run the summary step for this lesson."
CHECK_BAD = (
    "{target} is empty, longer than {limit} characters, not UTF-8 text, or holds HTML, a link "
    "or a web address. It needs to be made again."
)

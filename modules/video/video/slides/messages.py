"""Every user-facing string of the slide index step (PRD UI-05). None quotes ffmpeg's text."""

LESSON_INVALID = (
    "The lesson must be a relative folder in the media store, such as "
    "courses/intro/01-basics/01-welcome, and not under .pending/ or .trash/. Nothing was read."
)
NO_LESSON = (
    "Name the lesson folder, on the command line or as 'lesson' in the --config file."
)
LESSON_PUBLISHED = (
    "This lesson is published (it has lesson.json), so its slides were not changed. "
    "Re-processing a published lesson is not built yet."
)
NO_VIDEO = "The lesson has no 720p.mp4. Run the transcode step first, then try again."
DETECT_FAILED = (
    "ffmpeg could not find the slides, so nothing was written. Check that 720p.mp4 plays, "
    "then try again."
)
WRITE_FAILED = (
    "The slides could not be saved, so the old ones were kept. Check the media store has space "
    "and is reachable, then try again."
)
ROLLBACK_FAILED = (
    "Saving failed and the old slides could not be put back. Copies are under .trash/ in the "
    "media store: move them back by hand (see the README, Undo)."
)
SWITCHED_OFF = (
    "The slide index is switched off (FEATURE_SLIDE_INDEX=false). Nothing was done."
)
BAD_FLAG = "FEATURE_SLIDE_INDEX must be true or false. Fix it and run the step again."
BAD_THRESHOLD = (
    "--threshold must be a number above 0 and below 1, such as 0.3. Nothing was done."
)
STORE_FAILED = (
    "The media store could not be used ({detail}), so nothing new was written. "
    "Check the storage settings and run the step again."
)
CONFIG_FAILED = (
    "The --config file was refused. It must be a YAML mapping using only lesson (text), "
    "threshold (a number), dry-run and check (true or false), each once. Fix the file, or leave out --config."
)
UNEXPECTED = (
    "The slide index step stopped on an unexpected error ({error}). Check the lesson with --check, "
    "then try again; if it repeats, report the error name."
)
BAD_OPTIONS = "The options were not understood. Run with --help to see them."
BOTH_MODES = "Choose --dry-run or --check, not both. Nothing was done."
DRY_RUN = (
    "Dry run: ffmpeg would look for slide changes in 720p.mp4 (threshold {threshold}) and write "
    "slides.json and slides/ for {lesson}{replace}. Nothing was run or written."
)
DRY_RUN_REPLACE = "; the current files would first be copied to {trash}"
WRITTEN = "Wrote slides.json and {count} thumbnails for {lesson}. Check them before publishing."
UNDO_FIRST = "Undo: delete slides.json and the slides/ folder of {lesson}."
UNDO_REPLACED = "Undo: move the files in {trash} back to {lesson}."
CHECK_OK = "slides.json of {lesson} is valid and every thumbnail exists."
CHECK_MISSING = "slides.json does not exist. Run the slide index step for this lesson."
CHECK_INVALID = "slides.json does not match the slides contract. Run the step again."
CHECK_NO_THUMB = "{thumb} is missing. Run the slide index step again."

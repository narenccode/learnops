"""Every user-facing string of the manifest step (PRD UI-05). None holds file content."""

LESSON_INVALID = (
    "The lesson must be a relative folder in the media store, such as "
    "courses/intro/01-basics/01-welcome, and not under .pending/ or .trash/. Nothing was read."
)
NOT_A_LESSON_PATH = (
    "The lesson folder must look like courses/<course>/<nn>-<module>/<nn>-<lesson>, with a "
    "lowercase course name. Nothing was written."
)
NO_LESSON = (
    "Name the lesson folder, on the command line or as 'lesson' in the --config file."
)
NO_TITLE = "Give the lesson title with --title or as 'title' in the --config file."
PUBLISHED = (
    "This lesson already has lesson.json, so nothing was changed. "
    "Re-processing a published lesson is not built yet."
)
MISSING = (
    "{name} is missing, so lesson.json was not written. Run the step that makes it."
)
INVALID = "{name} is not valid, so lesson.json was not written. Run the step that makes it again."
WRONG_MAIN_TRACK = (
    "720p.mp4 is not 1280x720 with H.264 video and AAC audio. "
    "Run the transcode step again; a recording with no sound cannot be used."
)
PAST_THE_END = (
    "A chapter, slide or cue time is past the video length ({duration} s). Make that file again "
    "(for chapters, pass --duration-s {duration})."
)
MANIFEST_INVALID = (
    "The manifest would not match its contract, so nothing was written. Check the title and "
    "report this if it repeats."
)
WRITE_FAILED = (
    "lesson.json could not be saved, so the lesson is not published. Check the media store has "
    "space and is reachable, then try again."
)
STORE_FAILED = "The media store could not be used. Check the storage settings and run the step again."
CONFIG_FAILED = (
    "The --config file was refused. It must be a YAML mapping using only lesson and title (text), "
    "dry-run and check (true or false), each once. Fix the file, or leave out --config."
)
UNEXPECTED = (
    "The manifest step stopped on an unexpected error ({error}). Check the lesson with --check, "
    "then try again; if it repeats, report the error name."
)
BAD_OPTIONS = "The options were not understood. Run with --help to see them."
BOTH_MODES = "Choose --dry-run or --check, not both. Nothing was done."
DRY_RUN = (
    "Dry run: every file of {lesson} is valid. lesson.json would be written{cues}. "
    "Nothing was written."
)
DRY_RUN_CUES = ", after an empty cues.json"
WRITTEN = (
    "Wrote lesson.json for {lesson}. Its captions, chapters and summary are AI drafts that a "
    "mentor has not approved (approval is not built yet)."
)
UNDO = "Undo: delete {files} from {lesson}."
CHECK_OK = "lesson.json of {lesson} is valid and every file it names exists."
CHECK_MISSING = "lesson.json does not exist, so the lesson is not published."

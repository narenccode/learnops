"""Every user-facing string of the captions step in one place (PRD UI-05).

None quotes a path, a command, ffmpeg's text or the spoken words: any of them can hold personal data.
"""

PUBLISHED = (
    "This lesson is already published (it has lesson.json), so its captions were not changed. "
    "Re-processing a published lesson is not built yet; ask the Video module owner."
)
NO_VIDEO = (
    "The lesson has no 720p.mp4, so there is nothing to transcribe. "
    "Run the transcode step first, then try again."
)
NO_SOUND = (
    "The video has no sound track, so no captions were made. "
    "Check the recording, upload one with sound, and run the transcode step again."
)
AUDIO_FAILED = (
    "ffmpeg could not take the sound out of the video, so no captions were made. "
    "Check that 720p.mp4 plays, then try again."
)
TRANSCRIPT_INVALID = (
    "The speech result does not match the transcript contract (B5.4), so nothing was written. "
    "Try again; if it repeats, report it to the model interface owner."
)
WRITE_FAILED = (
    "The new files could not be saved, so no file was changed. "
    "Check the media store has space and is reachable, then try again."
)
ROLLBACK_FAILED = (
    "Saving failed and the old files could not be put back. Copies of them are under "
    ".trash/ in the media store: move them back by hand (see the README, Undo)."
)

NO_DATABASE = (
    "VIDEO_DATABASE_URL is not set, so the speech call could not be logged and nothing was sent. "
    'Set it in the worker\'s environment (README, "Environment"), then try again.'
)
DATABASE_DOWN = (
    "The database for the speech call log could not be reached ({error}), so nothing was sent. "
    "Check that the database is running and VIDEO_DATABASE_URL is right, then try again."
)

DONE = (
    "Wrote transcript.en.json and captions.en.vtt for {lesson} ({cues} captions). "
    "They are AI drafts: a mentor must check them before the lesson is approved."
)
NO_SPEECH = (
    "No speech was found. Check the video's sound before approving the captions."
)
TRASHED = "The old files were copied to {keys}."
FAILED = "Captions were not made. {detail}"
UNEXPECTED = (
    "Captions stopped on an unexpected error ({error}). Check the lesson with --check, then try "
    "again; if it repeats, report the error name."
)

DRY_RUN = (
    "Dry run, nothing changed. For {lesson}: would read 720p.mp4, take out its sound with "
    "ffmpeg, send it to the speech provider '{provider}', and write {files}."
)
DRY_RUN_TRASH = "Existing files would first be copied to {keys}."

CHECK_OK = "OK: transcript.en.json and captions.en.vtt of {lesson} are valid."
CHECK_MISSING = "{name} is missing. Run the captions step for this lesson."
CHECK_BAD_JSON = "transcript.en.json is not readable JSON. Run the captions step again."
CHECK_BAD_TRANSCRIPT = "transcript.en.json does not match the transcript contract (B5.4). Run the captions step again."
CHECK_BAD_VTT = "captions.en.vtt is not valid: {problem}. Run the captions step again."

BAD_OPTIONS = "The options were not understood. Run with --help to see them."
NO_LESSON = (
    "Name a lesson folder, for example courses/<course>/<nn>-<module>/<nn>-<lesson>."
)
BAD_LESSON = (
    "The lesson must be a relative folder in the media store, not under .trash/ or .pending/. "
    "Check the name and try again."
)
BOTH_MODES = "Use --dry-run or --check, not both."
CONFIG_FAILED = "The --config file was refused: {detail} Fix the file and try again."
CONFIG_NOT_READABLE = "it could not be read as YAML."
CONFIG_NOT_MAPPING = "it must hold 'key: value' lines."
CONFIG_UNKNOWN_KEY = "it has a key that is not an option; use lesson, dry-run or check."
CONFIG_REPEATED_KEY = "a key appears twice; keep one of them."
CONFIG_BAD_TYPE = "'{key}' must be {kind}."

"""The texts of the checkpoint drafting command (PRD UI-05): what happened, then what to do. None of
them holds a chapter title, a spoken word or a question, which can hold personal data."""

BAD_OPTIONS = "Those options were not understood. Run with --help to see them."
OFF = "Checkpoint questions are off. Set FEATURE_CHECKPOINTS=true to turn them on. Nothing was done."
NO_DATABASE = "VIDEO_DATABASE_URL is not set. Set it to the Video module's database."
NOT_A_LESSON = (
    "That is not a lesson folder. Use the form courses/<course>/<module>/<lesson>, for example "
    "courses/python-101/01-intro/02-variables."
)
NOT_FOUND = "No such lesson. Check the folder name."
NOT_APPROVED = (
    "That lesson is not approved yet, so no question was drafted. Approve the lesson, then draft "
    "its questions again."
)
NO_CHAPTERS_FILE = "The lesson's chapters.json was not found, so no question was drafted. Process the lesson first."
BAD_CHAPTERS_FILE = "The lesson's chapters.json cannot be used, so no question was drafted. Process the lesson again."
TOO_MANY = "The lesson has {count} chapters. Checkpoint questions need at most 99, so none was drafted."
NO_SUCH_CHAPTER = (
    "The lesson has {count} chapters. Use --chapter with a number from 1 to {count}."
)
CHAPTER_APPROVED = (
    "Chapter {number} is approved already, so it was not drafted again. Drafting an approved "
    "chapter again is not available yet."
)
STORE_FAILED = "The lesson's files could not be read from the media store. Check the storage settings."
FAILED = "Nothing was changed: an unexpected error ({kind}). Try again."
CONFIG_FAILED = "The --config file could not be used. Check that it is YAML with the keys lesson, chapter, dry-run, check and remove."
CONFLICT = "--check and --remove cannot be used together. Use one of them."

DRY_RUN = (
    "Dry run: {count} chapters would each get up to {questions} questions (revision {revision}); "
    "{kept} already approved would be kept. Nothing was sent to the model or saved."
)
DRAFTED = "Chapter {number}: {count} questions drafted (revision {revision})."
FAILED_CHAPTER = (
    "Chapter {number}: no question was drafted ({reason}). Draft this chapter again."
)
KEPT = "Chapter {number}: already approved, kept."
SUMMARY = "{drafted} of {total} chapters drafted. Nothing is approved or published: a mentor approves each chapter first."
UNDO = "To undo, run this command again with --remove."
NO_ANSWER = "the model gave no usable answer"
MODEL_FAILED = "the model could not be used ({kind})"
MODEL_FAILED_RUN = "The model could not be used ({kind}). Check the model settings and that the model service is running, then try again."

CHECK_MISSING = "Chapter {number} has no questions yet. Draft it."
CHECK_STALE = (
    "Chapter {number} was made for an earlier version of the lesson. Draft it again."
)
CHECK_OK = "All {count} chapters have questions: {states}."

REMOVE_DRY = "Dry run: {count} checkpoint rows would be deleted. Nothing was changed."
REMOVED = "{count} checkpoint rows were deleted. Activities already added to Moodle must be removed there by hand."

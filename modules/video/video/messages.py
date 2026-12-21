"""Every user-facing string of the module lives here (PRD UI-05, root CLAUDE.md section 6).

Each message says what happened and what to do next.
"""

CONFIG_BAD_LOG_LEVEL = (
    "{name} is '{value}', which is not a log level. "
    "Set it to one of DEBUG, INFO, WARNING or ERROR, or remove it to use INFO."
)
CONFIG_BAD_PORT = (
    "{name} is '{value}', which is not a port number. "
    "Set it to a whole number from 1 to 65535, or remove it to use {default}."
)
CONFIG_BAD_SECONDS = (
    "{name} is '{value}', which is not a number of seconds above zero. "
    "Set it to a positive number such as 5, or remove it to use {default}."
)

WORKER_NO_ARGUMENTS = (
    "The worker takes no arguments, so it did not start (got {count}; their text is not "
    "repeated because it can hold a secret). Run `python -m video.worker` without arguments and "
    "set its options with VIDEO_ variables."
)
WORKER_HEALTH_PORT_UNAVAILABLE = (
    "The worker could not open its health port {port}, so it did not start. "
    "Free that port or set VIDEO_WORKER_HEALTH_PORT to another one."
)

WORKER_POLL_FAILED = (
    "The worker could not read or run the job queue. It will try again; check VIDEO_DATABASE_URL "
    "and that the database is running."
)
WORKER_NEEDS_LOCAL_STORE = (
    "The worker runs no jobs: the steps need local files, so set MEDIA_STORAGE=local."
)
SESSION_ENDED = "Your session has ended. Open the tool again from your Moodle course."
NOT_ALLOWED = "Only a mentor or administrator of the course can use this page."
WRONG_TOOL = "This session is for another tool. Open Video from your Moodle course."
GATEWAY_NOT_SET_UP = "Sign-in is not set up for Video yet. Tell your administrator."
GATEWAY_DOWN = "Your session could not be checked. Try again in a moment."
GATEWAY_BAD_ANSWER = "Your session could not be checked. Tell your administrator."
LESSON_NOT_FOUND = "That lesson is not in this course. Go back to the lesson list."
NOT_FAILED = (
    "This lesson has no failed processing to retry. Reload the list to see its state."
)
NOT_FROM_THE_PAGE = "The request did not come from the Video page, so nothing was changed. Reload the page."
STATUS_OFF = "The lesson pages are off: set VIDEO_LTI_GATEWAY_URL and VIDEO_DATABASE_URL to turn them on."
HEALTH_OK = "ok"
INTERNAL_ERROR = "Internal Server Error"

AUDIT_NOT_SET = (
    "Nothing was written: every change needs an audit entry (OPS-06), and VIDEO_DATABASE_URL is not set. "
    "Set it to the Video module's database address, or use --dry-run or --check."
)
AUDIT_UNAVAILABLE = (
    "Nothing was written: the audit entry could not be saved ({error}). Check VIDEO_DATABASE_URL and "
    "that the database is running."
)

CALL_LOG_NO_DATABASE = (
    "VIDEO_DATABASE_URL is not set, so the model call could not be logged and nothing was sent. "
    'Set it in the worker\'s environment (README, "Environment"), then try again.'
)
CALL_LOG_DATABASE_DOWN = (
    "The database for the model call log could not be reached ({error}), so nothing was sent. "
    "Check that the database is running and VIDEO_DATABASE_URL is right, then try again."
)

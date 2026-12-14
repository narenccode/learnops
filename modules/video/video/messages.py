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

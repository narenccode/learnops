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
    "The build worker takes no arguments, so it did not start (got: {arguments}). "
    "Run `python -m studio.worker` without arguments and set its options with STUDIO_ variables."
)

HEALTH_OK = "ok"

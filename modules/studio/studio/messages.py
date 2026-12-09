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
    "The build worker takes no arguments, so it did not start (got {count}; their text is not "
    "repeated because it can hold a secret). Run `python -m studio.worker` without arguments and "
    "set its options with STUDIO_ variables."
)
WORKER_HEALTH_PORT_UNAVAILABLE = (
    "The build worker could not open its health port {port}, so it did not start. "
    "Free that port or set STUDIO_WORKER_HEALTH_PORT to another one."
)

HEALTH_OK = "ok"

# --- the page renderer (page_html.py, FR-S-05) ----------------------------------------------------
PAGE_TABLE_HIDDEN = (
    "The marking table cannot be shown, because HTML before it is not closed.",
    "Close the HTML tag above the marking table, or remove it.",
)

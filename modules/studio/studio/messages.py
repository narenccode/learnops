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

ZIP_NOT_A_ZIP = "The file is not a zip archive. Export the course package as a zip and upload it again."
ZIP_DAMAGED = (
    "The zip is damaged and could not be unpacked. Create the zip again and upload it."
)
ZIP_TOO_LARGE = "The package is larger than {limit}. Remove large files from the package and upload it again."
ZIP_TOO_MANY_FILES = (
    "The package has more than {limit} files. Remove files the course does not need and upload "
    "it again."
)
ZIP_UNSAFE = (
    "The package holds a link, or a file name that could leave the package folder or cannot be "
    "stored on every system ({entry}). Rename or remove it and create the zip again."
)
ZIP_PATH_TOO_LONG = (
    "A file name in the package is longer than {bytes} bytes or has more than {depth} levels of "
    "folders ({entry}). Shorten the name or move the file up, and create the zip again."
)
ZIP_DUPLICATE = (
    "Two entries of the package would be the same file ({entry}), because capital letters do not "
    "tell file names apart on every system. Rename one of them."
)
ZIP_ENCRYPTED = "The zip is protected with a password. Create it again without one."
ZIP_COMPRESSION = (
    "The zip uses a compression method that is not supported. Create it again with the normal "
    "zip tool of your computer."
)
ZIP_NO_COURSE = (
    "The zip has no course.yaml at the top or in its one folder, so it is not a course package. "
    "Create the zip from the package folder."
)
ZIP_FOLDER_NO_COURSE = "The folder has no course.yaml, so it is not a course package. Choose the package folder."
ZIP_TARGET_NOT_EMPTY = "The folder for the package already holds files, so nothing was unpacked. Choose an empty one."
ZIP_INSIDE_FOLDER = "The zip cannot be written inside the folder it packs. Choose a place outside the package."

# --- the page renderer (page_html.py, FR-S-05) ----------------------------------------------------
PAGE_TABLE_HIDDEN = (
    "The marking table cannot be shown, because HTML before it is not closed.",
    "Close the HTML tag above the marking table, or remove it.",
)

"""Every user-facing text of the zip library (PRD UI-05): what happened and what to do next."""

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

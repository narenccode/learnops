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
WORKER_NO_WORK = (
    "The build worker has no database or no package storage set, so it takes no jobs. "
    "Set STUDIO_DATABASE_URL and STUDIO_STORAGE_ROOT to let it build."
)
CONFIG_BAD_TIMEZONE = (
    "{name} is '{value}', which is not a time zone name. "
    "Set it to a name such as Asia/Kolkata or UTC, or remove it to use {default}."
)
CONFIG_BAD_FLAG = (
    "{name} is '{value}', which is not true or false. Write true to switch it on or false "
    "to switch it off, then start the service again."
)
CONFIG_BAD_PROTECTED = (
    "{name} is not valid: {reason} Set it to a comma-separated list of idnumbers such as "
    "final-project,course-feedback, or remove it."
)
CONFIG_BAD_PROTECTED_SECTION = (
    "{name} is '{value}', which is not a section number. Set it to the whole number (1 or more) of the "
    "section your template keeps for its protected items, or remove it."
)
BUILD_MODE_NOT_AVAILABLE = (
    "The sections-only mode is not available yet, so this build was not made. "
    "Request a full build, or wait for the release that adds sections-only."
)
BUILD_STORAGE_READ_FAILED = (
    "The package could not be read from storage just now, so it was not built. "
    "Request the build again in a minute, and tell the LearnOps administrator if it keeps happening."
)
BUILD_STORAGE_WRITE_FAILED = (
    "The backup file could not be stored just now, so the build failed and no file was kept. "
    "Request the build again in a minute, and tell the LearnOps administrator if it keeps happening."
)
BUILD_GAVE_UP = (
    "The worker stopped {attempts} times before this build finished, so it was not tried again. "
    "Request the build again, and tell the LearnOps administrator if it keeps failing."
)

CONFIG_BAD_URL = (
    "{name} is '{value}', which is not a web address. Set it to the address of the LTI gateway, "
    "for example http://gateway:8000, or remove it."
)

CONFIG_BAD_DATABASE_URL = (
    "{name} is not a PostgreSQL address (its text is not repeated here because it can hold a "
    "password). Set it to a postgresql:// address, or remove it."
)

HEALTH_OK = "ok"

SESSION_ENDED = "Your session has ended or was not found. Open Course Studio again from your course in Moodle."
NOT_ALLOWED = "Course Studio is not available to you. Use your course in Moodle."
WRONG_TOOL = (
    "Your session was opened for a different tool. Open Course Studio again from your course in "
    "Moodle."
)
GATEWAY_NOT_CONFIGURED = (
    "Course Studio cannot check your Moodle sign-in because STUDIO_LTI_GATEWAY_URL is not set. "
    "Ask the LearnOps administrator to set it."
)
GATEWAY_DOWN = (
    "Course Studio could not check your Moodle sign-in just now. Try again in a minute, and tell "
    "the LearnOps administrator if it keeps happening."
)
GATEWAY_BAD_ANSWER = (
    "The sign-in service gave an answer that Course Studio cannot use, so nothing was opened. "
    "Tell the LearnOps administrator."
)
GATEWAY_NOT_SET_UP = (
    "Course Studio is not registered with the sign-in service yet. Ask the LearnOps administrator "
    "to finish the Moodle tool setup."
)
DATABASE_NOT_CONFIGURED = (
    "Course Studio cannot reach its database because STUDIO_DATABASE_URL is not set. Ask the "
    "LearnOps administrator to set it."
)
DATABASE_DOWN = (
    "Course Studio could not reach its database just now, so nothing was changed. Try again in "
    "a minute, and tell the LearnOps administrator if it keeps happening."
)
COURSE_NOT_LINKED = (
    "This course is not set up for Course Studio yet. Open Course Studio again from the course in "
    "Moodle; if it is still refused, ask the LearnOps administrator."
)
OTHER_COURSE = "This package belongs to a different course. Open Course Studio from that course in Moodle."

ZIP_NOT_A_ZIP = (
    "The file is not a zip archive. Export the course package as a zip and try again."
)
ZIP_DAMAGED = "The zip is damaged and could not be unpacked. Create the zip again."
ZIP_TOO_LARGE = "The package is larger than {limit}. Remove large files from the package and create the zip again."
ZIP_TOO_MANY_FILES = (
    "The package has more than {limit} files. Remove files the course does not need and create "
    "the zip again."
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
ZIP_MEMBER_MISSING = (
    "The package has no file {entry}. Add it to the package, or change the course.yaml entry "
    "that names it."
)
ZIP_MEMBER_TOO_LARGE = (
    "The file {entry} is larger than {limit}, so it is not shown in the preview. Split it into "
    "smaller files."
)

# --- the outline and the preview of a stored package (preview_web.py, FR-S-05) ---------------------
PREVIEW_SECTION_NOT_FOUND = (
    "This package has no week {section}. Choose one of the weeks in the outline."
)
PREVIEW_COURSE_UNREADABLE = (
    "The stored course.yaml cannot be read ({reason}). Open the package in the editor or run "
    "studio validate on it, fix that, and save a new version."
)
PREVIEW_REASON_NOT_TEXT = "it is not text"
PREVIEW_REASON_NOT_YAML = "it is not valid YAML"
PREVIEW_REASON_SHAPE = "{where} is missing or has the wrong kind of value"
# --- one activity's text, and a preview of text that is not saved (activity_web.py, FR-S-01, FR-S-05) ---
ACTIVITY_NOT_FOUND = "This package has no activity {idnumber}. Choose one of the activities in the outline."
ACTIVITY_AMBIGUOUS = (
    "Two activities of this package have the idnumber {idnumber}, so Studio cannot tell which one to "
    "open. Make every idnumber unique in course.yaml and save a new version."
)
RENDER_BAD_REQUEST = (
    "The text to preview was not sent in the expected form, so nothing was shown. Reload the page and "
    "try again; tell your administrator if it happens again."
)
RENDER_BUSY = (
    "Studio is making other previews right now, so this one was not made. Wait a few seconds and "
    "choose Preview again."
)
RENDER_TOO_LARGE = "The text is longer than {limit}, so it was not previewed. Split it into smaller pages."
RENDER_LENGTH_REQUIRED = "The text did not say how large it is, so it was not read. Reload the page and try again."
PREVIEW_BODY_HINT = (
    "Fix the file named in course.yaml and save a new version; the other activities are shown "
    "as they are."
)
PREVIEW_BODY_NOT_TEXT = (
    "The file {entry} is not text in UTF-8, so it is not shown. Save it as UTF-8 text."
)
# --- the page renderer (page_html.py, FR-S-05) ----------------------------------------------------
PAGE_TABLE_HIDDEN = (
    "The marking table cannot be shown, because HTML before it is not closed.",
    "Close the HTML tag above the marking table, or remove it.",
)


# --- packages and their versions (package_store.py, FR-S-02) -------------------------------------------
CONFIG_STORAGE_ONLY_LOCAL = (
    "STUDIO_STORAGE_STORAGE is not 'local'. Release 2 keeps packages in a folder only. "
    "Set STUDIO_STORAGE_STORAGE to 'local' (or remove it) and set STUDIO_STORAGE_ROOT."
)
STORE_SLUG_BAD = (
    "The package name must use lowercase letters and digits, with single hyphens between "
    "words, for example intro-course. Choose another name."
)
STORE_SLUG_TAKEN = (
    "This course already has a package with that name. Open it, or choose another name."
)
STORE_CONFLICT = (
    "Someone saved this package after you opened it, so your save was not stored. "
    "Open the latest version, make your change again and save."
)
STORE_NOT_FOUND = (
    "That package or version was not found in this course. Go back to the list of packages "
    "and open it from there."
)
STORE_STORAGE_FAILED = (
    "The package could not be stored just now, so nothing was saved and the earlier version is "
    "unchanged. Try again in a minute, and tell the LearnOps administrator if it keeps happening."
)
STORE_CONTENT_CHANGED = (
    "The stored copy of this version no longer matches what was saved, so it was not used. "
    "Tell the LearnOps administrator, who can restore the packages from the backup."
)
STORE_READBACK_FAILED = (
    "The package was saved, but Course Studio could not read it back just now. Open the list of "
    "packages again to see it."
)
STORE_DATABASE_FAILED = (
    "Course Studio could not reach its database just now, so nothing was saved. Try again in a "
    "minute, and tell the LearnOps administrator if it keeps happening."
)

# Reading stored packages (the package routes). The store's own messages speak of saving, so a read
# says what was not shown instead (PRD UI-05).
PACKAGES_NOT_CONFIGURED = (
    "Course Studio cannot read packages because STUDIO_DATABASE_URL or STUDIO_STORAGE_ROOT is not "
    "set. Ask the LearnOps administrator to set both."
)
PACKAGES_DATABASE_READ_FAILED = (
    "Course Studio could not reach its database just now, so the packages cannot be shown. Try "
    "again in a minute, and tell the LearnOps administrator if it keeps happening."
)
PACKAGES_STORAGE_READ_FAILED = (
    "Course Studio could not read the stored package just now. Try again in a minute, and tell "
    "the LearnOps administrator if it keeps happening."
)
PACKAGES_FAILED = (
    "Course Studio could not read the package. Try again in a minute, and tell the LearnOps "
    "administrator if it keeps happening."
)

# Creating a package from an upload (the create route; PRD UI-05, SEC-05, SEC-09, OPS-06).
STORE_AUDIT_FAILED = (
    "The package was not saved because the record of who saved it could not be written. Nothing "
    "was changed. Try again in a minute, and tell the LearnOps administrator if it keeps happening."
)
PACKAGES_NOT_CONFIGURED_TO_SAVE = (
    "Course Studio cannot save packages because STUDIO_DATABASE_URL or STUDIO_STORAGE_ROOT is not "
    "set. Ask the LearnOps administrator to set both."
)
UPLOAD_CSRF_REFUSED = (
    "This save did not come from Course Studio's own page, so nothing was saved. Open Course "
    "Studio again from the course in Moodle and save from there."
)
UPLOAD_LENGTH_REQUIRED = (
    "The upload did not say how large it is, so it was not read and nothing was saved. Upload the "
    "zip as one file from Course Studio."
)
UPLOAD_GATEWAY_URL_NOT_SET = (
    "Course Studio cannot check where a save comes from because GATEWAY_BASE_URL is not set. Ask "
    "the LearnOps administrator to set it to the address users open."
)
ACTIVITY_BAD_BASE = (
    "The save did not say which version you opened. Reload the package in Course Studio, open the "
    "activity again and save from there."
)
ACTIVITY_LENGTH_REQUIRED = (
    "The text did not say how large it is, so it was not read and nothing was saved. Save it again "
    "from Course Studio."
)
ACTIVITY_TEXT_TOO_LARGE = (
    "The text is larger than {limit}. Split it over more than one activity, or remove what the "
    "course does not need, and save again."
)
ACTIVITY_TEXT_NOT_UTF8 = (
    "The text is not valid UTF-8 text, so nothing was saved. Save it again from Course Studio, or "
    "remove any special characters that came from another program."
)
ACTIVITY_PROTECTED = (
    "The activity {idnumber} is a protected item (the final project, the course feedback or an item "
    "your site protects). Course Studio never changes it; change it in Moodle."
)
ACTIVITY_NO_BODY = (
    "The activity {idnumber} has no text file in course.yaml, so there is nothing to save the text "
    "into. Add a body file to the activity first."
)
ACTIVITY_BODY_SHARED = (
    "The text file of the activity {idnumber} is also used by another activity, so saving here would "
    "change both. Give each activity its own file in course.yaml and save a new version."
)
ACTIVITY_BODY_UNSAFE = (
    "The text file named for the activity {idnumber} is not a file inside the package, so it was not "
    "changed. Fix the path in course.yaml and save a new version."
)
ACTIVITY_BODY_MISSING = (
    "The text file named for the activity {idnumber} is not in the package, so it was not changed. "
    "Add the file or fix the path in course.yaml and save a new version."
)
CONFIG_BAD_LIMIT = (
    "{name} is '{value}', which is not a whole number above zero. Set it to a number such as "
    "{default}, or remove it to use {default}."
)
CONFIG_BAD_PRACTICE_NUMBER = (
    "{name} is '{value}', which is not a whole number from {low} to {high}. Set it to a number such as "
    "{default}, or remove it to use {default}."
)


# --- the command line (cli.py, FR-S-11, OPS-05) ---------------------------------------------------
CLI_USAGE = (
    "Usage: studio validate <package folder or zip> [--dry-run | --check], or "
    "studio build <package folder or zip> --output <file.mbz> [--mode full] [--dry-run | --check]. "
    "Check the command and try again."
)
CLI_CONFIG_UNREADABLE = "The config file {path} cannot be read. Give a small YAML file of option names and values. Keys: {keys}."
CLI_CONFIG_UNKNOWN = "{path}: unknown key '{key}'. Use only these keys: {keys}."
CLI_CONFIG_TYPE = "{path}: '{key}' needs {wanted}. Keys: {keys}."
CLI_DRY_RUN_AND_CHECK = "Use --dry-run or --check, not both. Both only read the package, so either one is enough."
CLI_NO_SUCH_PATH = "There is no folder or zip at {path}. Check the path and try again."
CLI_UNREADABLE = "The package at {path} could not be read ({reason}). Check that you may open it and try again."
CLI_BAD_PROTECTED = (
    "STUDIO_PROTECTED_IDNUMBERS is not valid: {reason} Set it to a comma-separated list of "
    "idnumbers such as final-project,course-feedback, or remove it."
)
CLI_UNEXPECTED = (
    "Course Studio could not finish checking this package ({error}), so nothing was judged. "
    "Check that course.yaml is an ordinary file, and tell the LearnOps administrator if it keeps happening."
)
CLI_DRY_RUN = "Dry run: this command only reads the package, so nothing is changed."
CLI_PACKAGE = "Package: {name}"
CLI_ERROR = "Error {number}: {message}"
CLI_WHAT_TO_DO = "  What to do: {hint}"
CLI_RULES_NOT_RUN = (
    "Not checked: the course rules (FR-S-03, for example that every week has a task). "
    "They are not part of this command yet."
)
CLI_RESULT_CLEAN = (
    "Result: no B1 errors found. This is not a full check: see the lines that say "
    '"Not checked".'
)
CLI_RESULT_ONE = "Result: 1 B1 error found."
CLI_RESULT_MANY = "Result: {count} B1 errors found."

# `studio build` (FR-S-11): the package is built into one new file; nothing else is written.
CLI_BUILD_MODE_NOT_YET = (
    "The sections-only mode is not available in studio build yet. The library builds it, but this command "
    "offers it only after the harness has shown that a file in this mode merges into the template. "
    "Use --mode full."
)
CLI_BUILD_NEEDS_OUTPUT = (
    "Say where to write the file with --output <file.mbz>, or add --dry-run or --check "
    "to see what would be built without writing anything."
)
CLI_BUILD_BAD_SETTING = "A Studio setting is not valid: {reason} Correct it in your environment and try again."
CLI_BUILD_OUTPUT_EXISTS = (
    "There is already a file at {path}. studio build never replaces a file: "
    "choose another name with --output, or delete that file first."
)
CLI_BUILD_OUTPUT_FOLDER = (
    "The folder for {path} does not exist, so nothing was written. "
    "Create the folder, or choose another --output."
)
CLI_BUILD_WRITE_FAILED = (
    "The file at {path} could not be written ({reason}), and nothing was kept. "
    "Check that you may write there and that the disk has room, then try again."
)
CLI_BUILD_NEEDS_STORE = (
    "studio build keeps a record of every file it makes. Set STUDIO_DATABASE_URL and STUDIO_STORAGE_ROOT "
    "to Studio's database and storage folder, or add --dry-run or --check."
)
CLI_BUILD_DATABASE_FAILED = (
    "The database or the storage folder could not be used. Check the address, the folder and the account's "
    "grants, then try again. A build record may have been made: look at the package's builds in Studio."
)
CLI_BUILD_NOT_STORED = (
    "Result: not built. No package stored in Studio has exactly this content. Upload this package in "
    "Studio, or download the stored one and build that."
)
CLI_BUILD_MANY_STORED = "Result: not built. {count} packages have this content: {ids}. Choose one with --package-id <id>."
CLI_BUILD_STORED = "Stored version: {slug}, version {number}."
CLI_BUILD_STORED_UNKNOWN = (
    "Not checked: whether Studio stores this package, because no database is set."
)
CLI_BUILD_CURRENT = "A build of this version exists: {build}."
CLI_BUILD_NO_CURRENT = "No build of this version exists yet."
CLI_BUILD_RECORD = "Build record: {build}. To undo: studio build --undo {build}"
CLI_BUILD_NOT_COPIED = (
    "Build record: {build} is kept with its file. Download it from Studio, "
    "or undo it with studio build --undo {build}."
)
CLI_BUILD_NEEDS_PACKAGE = (
    "Name the package folder or zip to build, or use --undo <build id>."
)
CLI_BUILD_BAD_ID = (
    "An id looks like 3f2b1c4d-0000-4000-8000-000000000000. Check it and try again."
)
CLI_BUILD_UNDO_ALONE = (
    "--undo takes only the build id, with --dry-run or --check if you want."
)
CLI_BUILD_UNDONE = "Deleted build {build} and its file."
CLI_BUILD_WOULD_UNDO = "Would delete build {build} and its file. Nothing was changed."
CLI_BUILD_NO_UNDO = "Not deleted: there is no finished build {build} made by studio build. Builds asked for in Studio are kept."
CLI_BUILD_DRY_RUN = "Dry run: nothing is written."
CLI_BUILD_MODE = "Mode: {mode}"
CLI_BUILD_SECTION = "  Section {number}: {title}"
CLI_BUILD_ACTIVITY = "    {idnumber} ({kind})"
CLI_BUILD_WOULD_WRITE = "Would write: {path}"
CLI_BUILD_NO_OUTPUT_YET = "Would write: nothing yet, because no --output was given."
CLI_BUILD_NOT_BUILT_ONE = "Result: not built. 1 problem found."
CLI_BUILD_NOT_BUILT_MANY = "Result: not built. {count} problems found."
CLI_BUILD_RESULT_WOULD_BUILD = (
    "Result: the package would validate and build. Nothing was written."
)
CLI_BUILD_RESULT_BUILT = "Result: built {path} ({size} bytes, SHA-256 {sha})."
CLI_BUILD_NOT_RESTORED = (
    "Not checked: that Moodle restores this file. Only the harness shows that, "
    "so restore it on a test site before anyone relies on it."
)

# -- studio import-mbz (FR-S-11, FR-S-08) --------------------------------------------------------
CLI_IMPORT_DRY_RUN = "Dry run: nothing is written."
CLI_IMPORT_COUNTS = (
    "  {sections} sections and {activities} activities can be brought in."
)
CLI_IMPORT_ITEM = "  [{kind}] {place}: {message}"
CLI_IMPORT_FILE = "  would write {path}"
CLI_IMPORT_WRITTEN = "Written to {path}. To undo, delete that folder."
CLI_IMPORT_CLEAN = "Result: the package has no problems."
CLI_IMPORT_PROBLEMS = "Result: the package has problems. Fix the items marked [problem], then run studio validate."
CLI_IMPORT_NEEDS_OUTPUT = "Name the new folder with --output, or use --dry-run or --check to only read the backup."
CLI_IMPORT_OUTPUT_EXISTS = "{path} already exists, so nothing was written. Name a folder that does not exist yet."


# The `.mbz` writer (FR-S-06). Each message names the place and says what to do next.
BUILD_NOT_BUILT = "The package was not built. {reasons}"
BUILD_REASON = "{message} {hint}"
BUILD_MODE_MISMATCH = (
    "The build was asked for in {asked} mode, but course.yaml says `mode: {package}`. "
    "Set `mode` in course.yaml to {asked}, or ask for a {package} build."
)
BUILD_PROTECTED_SECTION_NOT_SET = (
    "The sections-only mode needs the number of the section your template keeps for its protected "
    "items, and none is set. Ask the LearnOps administrator to set STUDIO_PROTECTED_SECTION."
)
BUILD_PROTECTED_SECTION_TAKEN = (
    "Section {number} is the section your template keeps for its protected items "
    "(STUDIO_PROTECTED_SECTION), so a sections-only build must not write it. "
    "Give the section another number in course.yaml."
)
BUILD_NOTE_UNLOCK_OUTSIDE_PACKAGE = (
    "Section {number} waits for `{after}`, which is an activity of the template course and not in "
    "this file. A backup cannot carry that rule, so the section is written without it. Set the "
    "rule in Moodle after the merge."
)
# The second check of a sections-only build, made on the finished files (design section 4).
BUILD_FOUND_IDNUMBER = (
    "The finished file holds the protected idnumber `{idnumber}` in {place}, so it was not "
    "written. This should not happen: tell the LearnOps administrator."
)
BUILD_FOUND_SECTION = (
    "The finished file holds section {number}, which a sections-only build must not write "
    "({place}), so it was not written. This should not happen: tell the LearnOps administrator."
)
BUILD_FOUND_COMPLETION = (
    "The finished file holds course completion criteria, which a sections-only build must not "
    "write, so it was not written. This should not happen: tell the LearnOps administrator."
)
BUILD_FOUND_BADGE = (
    "The finished file holds a badge ({place}), which a sections-only build must not write, so "
    "it was not written. This should not happen: tell the LearnOps administrator."
)
BUILD_H5P = (
    "h5p activity `{idnumber}` is not built while practice is switched off. Set "
    "STUDIO_PRACTICE_ENABLED=true to build it, or remove it from the package to build the rest."
)
BUILD_H5P_NOT_A_PACKAGE = (
    "h5p activity `{idnumber}`: the file `{file}` is not an H5P package (a zip that holds "
    "h5p.json). Replace it with a file made for this activity."
)
BUILD_H5P_TOO_BIG = (
    "h5p activity `{idnumber}`: the file `{file}` is larger than {limit}, so it was not added. "
    "Use a smaller file."
)
BUILD_URL = (
    "URL activity `{idnumber}` cannot be built yet, because the course package format does not "
    "say where a web address comes from. Remove it from the package for now."
)
BUILD_TABLE_PROBLEM = "Assignment `{idnumber}`: {message} {hint}"
BUILD_PAGE_PROBLEM = "`{idnumber}`: {message} {hint}"
BUILD_BAD_CHARACTER = (
    "{place} holds a character that a Moodle backup cannot store (code U+{code:04X}). "
    "Remove it and build again."
)
BUILD_UNKNOWN_TIMEZONE = (
    "The time zone '{name}' is not known, so the dates in the package could not be set. "
    "Use a name such as Asia/Kolkata or UTC."
)
BUILD_BAD_DATE = (
    "Section {number} has the start date '{value}', which is not a day in the calendar. "
    "Write it as YYYY-MM-DD, for example 2026-12-19."
)

# -- the build routes (FR-S-09): asking for a build, reading it and downloading it ------------
BUILDS_NOT_CONFIGURED = (
    "Course Studio cannot build packages because STUDIO_DATABASE_URL or STUDIO_STORAGE_ROOT is not "
    "set. Ask the LearnOps administrator to set both."
)
BUILD_BAD_MODE = (
    'Say which build you want, for example {"mode": "full"}. The mode is "full"; '
    '"sections-only" comes in a later release.'
)
BUILD_BAD_LIMIT = (
    "The page size must be a whole number from 1 to 200. Leave it out to get the usual page, or ask "
    "for a number in that range."
)
BUILD_BAD_CURSOR = (
    "The place to continue from is not a build of this package. Ask for the list again from the "
    "start, and use the next_before value of each page to read on."
)
BUILD_BODY_TOO_LARGE = "The request is larger than a build request can be, so nothing was queued. Send only the mode."
BUILD_LENGTH_REQUIRED = "The request did not say how large it is, so nothing was queued. Send it again from Course Studio."
BUILD_AUDIT_FAILED = (
    "The build was not queued because the record of who asked for it could not be written. Nothing "
    "was changed. Try again in a minute, and tell the LearnOps administrator if it keeps happening."
)
BUILD_DATABASE_FAILED = (
    "Course Studio could not reach its database just now, so the build was not queued or shown. Try "
    "again in a minute, and tell the LearnOps administrator if it keeps happening."
)
BUILD_READBACK_FAILED = (
    "The build was queued, but Course Studio could not show it just now. Open the build list in a "
    "minute: it will be there."
)
BUILD_NOT_READY = (
    "This build is not finished yet, so there is no file to download. Wait a minute and open the "
    "build again."
)
BUILD_DOWNLOAD_FAILED = "This build failed, so there is no file to download. {reasons} Fix the package and build again."
BUILD_DOWNLOAD_RESTORE_FAILED = (
    "The restore test of this build failed, so the file is not handed out: {message} Fix the package "
    "and build again."
)
BUILD_RESTORE_FAILED_NO_MESSAGE = "The harness gave no reason."
BUILD_FILE_CHANGED = (
    "The stored file of this build no longer matches what was written, so it was not sent. Tell the "
    "LearnOps administrator, who can build it again from the stored package."
)
BUILD_FILE_UNREADABLE = (
    "The file of this build could not be read from storage just now. Try again in a minute, and tell "
    "the LearnOps administrator if it keeps happening."
)

# Validation of a stored version (FR-S-03), recorded by the worker.
VALIDATION_GAVE_UP = (
    "This version could not be checked after {attempts} tries. Save it again; if it fails again, "
    "ask an administrator."
)
VALIDATION_STORAGE_READ_FAILED = (
    "The stored version could not be read, so it was not checked. Save it again, or ask an "
    "administrator."
)

IMPORT_AUDIT_FAILED = "The import could not be recorded, so it was not started. Try again, or ask an administrator."
IMPORTS_NOT_CONFIGURED = (
    "Importing is not set up on this server. Ask an administrator to set Studio's database and package "
    "storage."
)
IMPORT_GAVE_UP = (
    "This backup could not be imported after {attempts} tries. Upload it again; if it fails again, "
    "ask an administrator."
)
IMPORT_STORAGE_FAILED = (
    "The package storage could not be used, so the backup was not imported. Upload it again, or ask an "
    "administrator."
)

# --- Reverse import: a Moodle backup back to a package (FR-S-08) -------------------------------------
REVERSE_NOT_OPENABLE = (
    "The backup file {name} could not be opened. Check that the file is there and that it is a "
    ".mbz file, then try again."
)
REVERSE_NOT_A_BACKUP = (
    "{name} is not a Moodle backup that can be read: it is not a complete, compressed archive. Back "
    "up the course again in Moodle and use the .mbz file it makes."
)
REVERSE_UNSAFE_MEMBER = (
    "{name} holds an entry that is not allowed ({entry}), so nothing was read. Do not use this file. "
    "Back up the course again in Moodle."
)
REVERSE_DUPLICATE_ENTRY = "{name} holds the entry {entry} twice, so nothing was read. Back up the course again in Moodle."
REVERSE_TOO_MANY_ENTRIES = (
    "{name} holds more than {limit} entries, so nothing was read. Back up the course without "
    "files, or ask the LearnOps administrator for a larger limit."
)
REVERSE_TOO_LARGE = (
    "{name} unpacks to more than {limit} MB, so it was stopped and nothing was read. Back up the "
    "course without files, or ask the LearnOps administrator for a larger size limit."
)
REVERSE_PRACTICE_TOO_LARGE = (
    "{name} holds practice items whose files would take {total} MB in the package, more than the "
    "{limit} MB limit, because every item gets its own copy of its file. Nothing was written. Remove "
    "some practice items in Moodle and back up again, or ask the LearnOps administrator for a larger "
    "size limit."
)
REVERSE_XML_TOO_LARGE = (
    "{entry} inside {name} is larger than {limit} MB for an .xml file, so nothing was read. Back up "
    "the course again in Moodle; if it happens again, tell the LearnOps administrator."
)
REVERSE_MISSING_FILE = (
    "{name} has no {entry}, so it is not a complete course backup. Back up the whole course again "
    "in Moodle, with its activities."
)
REVERSE_BAD_XML = (
    "{entry} in {name} could not be read as XML ({reason}). Back up the course again in Moodle; if "
    "it happens again, send the file to the LearnOps administrator."
)
REVERSE_MISSING_FIELD = (
    "{entry} in {name} has no {field}, so the course could not be read. Back up the course again "
    "in Moodle."
)
REVERSE_UNKNOWN_TIMEZONE = (
    "The time zone '{name}' is not one Studio knows, so nothing was read. Use a name such as "
    "Europe/London or UTC."
)
REVERSE_NOTHING = (
    "{name} holds nothing Studio can bring in: no section has a page, an assignment or a label "
    "with an idnumber a package accepts. Nothing was imported. Check that the right course was "
    "backed up."
)

# What the report says about one item. `place` names where; each message says what to do.
REPORT_KIND = (
    "A {kind} is not something Studio makes, so it was left out. Add it in Moodle after the "
    "package is restored."
)
REPORT_WEB_LINK = (
    "A web link was left out: a package has no place for its address. Add the link in Moodle after "
    "the package is restored, or put it in the text of a page."
)
REPORT_NO_IDNUMBER = (
    "It has no idnumber that a package accepts (lowercase letters and digits with single hyphens), "
    "so it was left out. Give it an idnumber in Moodle and import again."
)
REPORT_DUPLICATE = (
    "The idnumber `{idnumber}` is already used by an item before it, so this one was left out. "
    "Give each its own idnumber in Moodle and import again."
)
REPORT_GENERAL_SECTION = (
    "It is in the general section (section 0), which a package has no place for, so it was left "
    "out. Move it into a week in Moodle and import again."
)
REPORT_SECTION_EMPTY = (
    "Nothing in this section could be brought in, so the section was left out."
)
REPORT_SECTION_BLANK = (
    "This section is empty, so it was left out. There is nothing to do."
)
REPORT_PROTECTED = (
    "`{idnumber}` is a protected course item that the course template owns, so it was left out. It "
    "stays in the Moodle course; there is nothing to do."
)
REPORT_SLUG = (
    "Moodle stores no slug, so it was made from the short name: `{slug}`. Change it in course.yaml "
    "if you want another one; it cannot change after the first build."
)
REPORT_HIDDEN = (
    "It is hidden in Moodle. A package has no hidden items, so it was imported as learners see it. "
    "Take it out of the package if it should stay hidden."
)
REPORT_MEDIA = (
    "Its text refers to files kept in Moodle (pictures or downloads). The files were not imported, "
    "so those links are broken in the package. Add the files to the package and fix the links."
)
REPORT_H5P_NO_FILE = (
    "The H5P activity `{idnumber}` was left out: the backup does not name its .h5p file. Add the "
    "practice item again in Studio, or add the H5P activity in Moodle after the package is restored."
)
REPORT_H5P_MISSING = (
    "The H5P activity `{idnumber}` was left out: its .h5p file is listed in the backup but is not "
    "in it (or is larger than {limit}). Make the backup again, with the file, and import again."
)
REPORT_H5P_TOO_BIG = (
    "The H5P activity `{idnumber}` was left out: its .h5p file is larger than {limit}, which is "
    "more than a practice item needs. Use a smaller file."
)
REPORT_H5P_HASH = (
    "The H5P activity `{idnumber}` was left out: its .h5p file does not match the size or the hash "
    "the backup lists for it, so it may have changed after the backup was made. Make the backup again."
)
REPORT_H5P_NOT_PACKAGE = (
    "The H5P activity `{idnumber}` was left out: its file is not an H5P package (a zip that holds "
    "h5p.json). Replace it with a file made for this activity."
)
REPORT_REMOVED = (
    "When the course is built, the cleaning takes out: {removed}. Remove them from the text if they "
    "are not wanted."
)
REPORT_CHANGED = (
    "The text does not read back exactly as Moodle showed it. Open the preview and fix the text if "
    "it is wrong."
)
REPORT_COMPLETION = (
    'It is not set to complete when a learner submits, but a package can only say "submit" for an '
    "assignment, so it was set. Change it in Moodle if that is wrong."
)
REPORT_ACTIVITY_RULE = (
    "It has an access rule of its own, which a package cannot hold (only a section has one), so "
    "the rule was not imported. Put the rule on the section instead. The rule was: {rule}"
)
REPORT_UNLOCK = (
    'Its unlock rule is not one a package can say (only "complete the earlier task" and "from a '
    'start date"), so the section was imported open. Check who may open it. The rule was: {rule}'
)
REPORT_UNLOCK_LEFT_OUT = (
    "Its unlock rule waits for an item that was left out, so the section was imported open. Check "
    "who may open it."
)
REPORT_SECTION_TITLE = (
    "Section {number} has no name in Moodle, so it was called 'Section {number}'. Change the "
    "title in course.yaml if you want another one."
)
REPORT_TIME_OF_DAY = (
    "Its start time is {time}, but a package keeps only the date, so the time of day is dropped "
    "and the date {date} is kept."
)
REPORT_TABLE_MISSING = (
    "An assignment needs a marking table and this one has none. Add one in the package, or in "
    "Moodle before you import again."
)
REPORT_TABLE_UNREADABLE = "The marking table cannot be read. {message} {hint}"
REPORT_TABLE_CELL = (
    "A cell of the marking table holds a '|' or a line break, which the table form of a package "
    "cannot write, so the table stays as HTML. Rewrite the cell in Moodle and import again."
)
REPORT_POINTS = (
    "Its maximum grade ({grade}) is not a whole number of points, which a package needs. Set a "
    "whole number of points in Moodle and import again."
)
REPORT_PACKAGE_PROBLEM = "{message} {hint}"

# -- studio record-restore (FR-S-09, design item 40) ---------------------------------------------
RESTORE_NO_BUILD = (
    "There is no build with this id. Check that the report is from a file Studio built."
)
RESTORE_NOT_GENERATED = (
    "The build is {state}, so it has no file that could have been restored."
)
RESTORE_OTHER_FILE = (
    "The file is not the one this build made (its SHA-256 differs). Download the build's file, restore "
    "that one, and record its report."
)
RESTORE_OTHER_OUTCOME = "The build is already recorded as {outcome}. If that was wrong, run record-restore --undo first."
CLI_RESTORE_BAD_REPORT = "{path} is not a restore report of the harness (build_id, moodle_version, outcome, message)."
CLI_RESTORE_NEEDS_REPORT = (
    "Give the harness's report file, or for --undo the build with --build-id <id>."
)
CLI_RESTORE_BUILD_ID_FOR_UNDO = "--build-id is only for --undo, without a report file. Run it again with one or the other."
CLI_RESTORE_BAD_BUILD_ID = (
    "--build-id is not a build id of Studio. Copy the id from the build's history."
)
CLI_RESTORE_NEEDS_FILE = (
    "Name the restored file with --mbz, so that it can be checked against the build."
)
CLI_RESTORE_BAD_SETTING = "A setting is wrong: {reason}"
CLI_RESTORE_NO_DATABASE = (
    "Set STUDIO_DATABASE_URL to the database of Studio, then run it again."
)
CLI_RESTORE_DATABASE_FAILED = "The database could not be used, so nothing was recorded. Check the address and the account's grants."
CLI_RESTORE_REFUSED = "Not recorded: {reason}"
CLI_RESTORE_RECORDED = "Recorded: build {build} is now {outcome}."
CLI_RESTORE_WOULD = (
    "Would record: build {build} becomes {outcome}. Nothing was written."
)
CLI_RESTORE_UNCHANGED = "Nothing to do: build {build} is already {outcome}."

PRACTICE_UNKNOWN_KIND = "'{kind}' is not a kind of practice item. Use one of: {kinds}."
PRACTICE_NOT_VALID = "The model's answer does not fit the {kind} format, so this draft was not kept. Generate it again."
PRACTICE_NO_ITEM = (
    "There is no item {item} in this draft. Choose one of the items on the card."
)
PRACTICE_BAD_ITEM_STATE = (
    "'{state}' is not a state an item can have. Use one of: {states}."
)
PRACTICE_NO_DRAFT = "There is no such draft. Open the list of drafts and choose one."
PRACTICE_DRAFT_STATE = (
    "This draft is {state}, so it cannot be changed this way. It must be {needed}."
)
PRACTICE_BAD_ITEM_COUNT = "Ask for {low} to {high} items, not {value}."
PRACTICE_BAD_SOURCE = (
    "The {field} of the model call is empty, so the draft was not saved. Say which prompt, provider "
    "and model made it."
)
PRACTICE_NOT_CONFIGURED = (
    "Practice drafts are not available on this site yet because the packages database is not set up for "
    "them. Tell the LearnOps administrator."
)
PRACTICE_BAD_BODY = (
    'The request is not a JSON object like {{"week": "wk-01", "kind": "question_set"}}. Send '
    "the week's idnumber and one kind, and optionally a count."
)
PRACTICE_BODY_TOO_LARGE = (
    "The request is larger than {limit} bytes, which is far more than a draft request needs. Send only "
    "the week, the kind and the count."
)
PRACTICE_BAD_WEEK = (
    "The week must be the idnumber of a section of the package, such as wk-01: lower case letters and "
    "digits, separated by single hyphens. Send the section's idnumber."
)
PRACTICE_NO_VERSION = (
    "This package has no saved version yet, so there is no week to draft from. Save the package first, "
    "then ask again."
)
PRACTICE_REQUEST_AUDIT_FAILED = (
    "The request was not queued because it could not be recorded in the audit log. Ask again; if it "
    "keeps failing, tell the LearnOps administrator."
)
PRACTICE_EDIT_NOT_VALID = (
    "Your change does not fit the {kind} format (see: {where}). Nothing was saved. Fix that part and "
    "save again."
)
PRACTICE_BAD_REVIEW_BODY = (
    'Send the id of the item as "item_id" (for example "i1"){content}.'
)
PRACTICE_REVIEW_CONTENT = ' and the whole new item as "content", an object'
PRACTICE_REVIEW_BODY_TOO_LARGE = (
    "That item is larger than {limit} bytes. Make it shorter and save again."
)
PRACTICE_REVIEW_AUDIT_FAILED = (
    "Your choice was not saved because it could not be recorded in the audit log. Try again; if it "
    "keeps failing, tell the LearnOps administrator."
)
PRACTICE_GAVE_UP = (
    "The draft was started {attempts} times and the worker stopped each time, so it was given up. Ask "
    "again; if it keeps failing, tell the LearnOps administrator."
)
PRACTICE_MODEL_FAILED = (
    "The model could not make a usable draft, so none was saved. Ask again; if it keeps failing, tell "
    "the LearnOps administrator."
)
PRACTICE_ANSWER_REFUSED = "The model's answer did not pass the checks, so none of it was saved: {reason} Ask again."
PRACTICE_LAB_MODEL_ONLY = (
    "Practice drafts are made by the lab model only, and this site is set to use a hosted model, so no "
    "draft was made. Ask the LearnOps administrator to set MODEL_PROVIDER to local for the worker."
)
PRACTICE_CALL_LOG_DOWN = (
    "The log of model calls could not be opened, so no draft was made. Ask again; if it keeps failing, "
    "tell the LearnOps administrator."
)
PRACTICE_NO_WEEK = (
    "The package has no week with the idnumber {week}, so no draft was made. Ask for a week that is in "
    "the package."
)
PRACTICE_NO_TEXT = (
    "The week {week} has no page or label text to draft from, so no draft was made. Add a page to the "
    "week, save the package, and ask again."
)
PRACTICE_VERSION_UNREADABLE = (
    "The stored version of the package could not be read, so no draft was made. Save the package again "
    "and ask again."
)
PRACTICE_BAD_DAYS = "Keep drafts for 1 to 365 days, not {value}."
PRACTICE_TOO_MANY = (
    "The model gave {count} {things}, but at most {limit} were asked for, so this draft was not "
    "kept. Generate it again."
)
PRACTICE_THINGS = {
    "question_set": "questions",
    "drag_and_drop": "exercises",
    "branching": "scenes",
}
PRACTICE_QUESTION_REPEATS = (
    "The right answer and the wrong answers of question {number} are not all different. "
    "Edit the question so every answer differs, or drop it."
)
PRACTICE_EXERCISE_REPEATS = (
    "Two items, two targets or two steps of exercise {number} are the same. "
    "Edit the exercise so each one differs, or drop it."
)
PRACTICE_NODE_SAME_ID = (
    "The id of node {number} is the same id as an earlier node's. "
    "Give every node its own id, or ask for a new scenario."
)
PRACTICE_START_MISSING = (
    "The start of the scenario is not one of its nodes. Ask for a new scenario."
)
PRACTICE_CHOICE_TARGET_MISSING = (
    "A choice in node {number} leads to a node that does not exist. "
    "Point the choice at an existing node, or ask for a new scenario."
)
PRACTICE_ENDING_HAS_CHOICES = (
    "Choices were found in node {number}, which is marked as an ending. "
    "Remove its choices or unmark the ending."
)
PRACTICE_TOO_FEW_CHOICES = (
    "A node that is not an ending needs at least two choices, and node {number} has fewer. "
    "Add a choice or mark it as an ending."
)
PRACTICE_NO_ENDING = "The scenario has no ending that can be reached from the start. Ask for a new scenario."
PRACTICE_NODE_UNREACHABLE = (
    "From the start, node {number} cannot be reached. "
    "Remove it or add a choice that leads to it."
)

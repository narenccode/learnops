"""Every user-facing text of the Course Checker (PRD UI-05, UI-07)."""

PROGRAM_HELP = "LearnOps Course Checker. Every command takes --dry-run, --check and --config (PRD OPS-05)."
HELP_DRY_RUN = "print what would be done; read no input and change nothing"
HELP_CHECK = "read-only status: exit 0 = OK, 1 = problems found, 2 = error"
HELP_CONFIG = (
    "YAML file whose keys are option names (decision 0020); command-line values win"
)

HELP_CHECK_COMMAND = "check a course package or .mbz backup"
HELP_DIFF_COMMAND = "compare two course models"
HELP_ROLES_COMMAND = "run the role tests on the lab site"
HELP_INTEGRATION_COMMAND = "run the integration harness, or undo one of its runs"
HELP_RUNS_COMMAND = "manage stored runs"
HELP_RUNS_DELETE_COMMAND = "delete one stored run and what it kept"

HELP_INPUT = "the course package folder, or a Moodle backup file (.mbz)"
HELP_JSON = "print the report as JSON instead of text"
HELP_REFERENCE_MODEL = (
    "course model of the template course, used to compare protected items"
)
HELP_AS_OF = "date to treat as today, YYYY-MM-DD"
HELP_MODEL_A = "first course model (JSON)"
HELP_MODEL_B = "second course model (JSON)"
HELP_UNDO = "remove what the run with this id created"
HELP_RUN_ID = "id of the stored run"
HELP_EXPECTATIONS = "role-expectations YAML file of the course (design 6.5)"
HELP_COURSE = (
    "shortname of the lab course to test; default: the course named in the file"
)

PLAN_CHECK = "`checker check` would check {input} (reference model: {reference_model}, date: {as_of})."
PLAN_DIFF = "`checker diff` would compare {model_a} with {model_b}."
PLAN_ROLES = (
    "`checker roles` would open the course {course} as the "
    "visitor, the three test accounts and the administrator on 5 screen sizes, and check the "
    "texts in {expectations}. Nothing is opened now."
)
PLAN_INTEGRATION = (
    "`checker integration` would check the B8.2 sample package (or, with --build-id, the backup), restore the backup given with --backup into a new course, "
    "enrol the learner and mentor test accounts, run the role tests (--expectations: "
    "{expectations}; none means the B8.2 sample file) and write one report. Nothing is opened now."
)
PLAN_INTEGRATION_UNDO = (
    "`checker integration --undo` would remove what run {undo} recorded."
)
PLAN_RUNS_DELETE = "`checker runs delete` would delete the stored run {run_id}."
VALUE_NOT_GIVEN = "none"
ROLES_COURSE_FROM_FILE = "named in the expectations file"
VALUE_TODAY = "today"

DRY_RUN = (
    "Dry run: nothing is read or changed. {plan} This command is not built yet "
    "({requirement}, Release 1)."
)
DRY_RUN_BUILT = "Dry run: nothing is read or changed. {plan}"
NOT_BUILT = (
    "`checker {command}` is not built yet ({requirement}, Release 1), so nothing was checked "
    "or changed. Use --dry-run to see what it will do."
)
ERROR = "Error: {message}"
DRY_RUN_BUILT = "Dry run: nothing is read or changed. {plan}"
HELP_JSON = "print the result as JSON"

DIFF_SUMMARY = (
    "Differences: {differences}. Unmatched: {unmatched}. Not compared: {not_compared}."
)
DIFF_COURSE = "course"
DIFF_ITEM = "section {section}, {name}"
DIFF_CHANGED = "{kind}: {where}: {field} was {a}, now {b}"
DIFF_PRESENCE = "{kind}: {where}: {field}"
DIFF_UNMATCHED = "unmatched in model {side}: {where} (give it its own idnumber)"
DIFF_SKIPPED = "not compared: {where}: {field} ({reason})"
DIFF_UNREADABLE = (
    "{path} could not be read ({reason}). Give the path of a course model file."
)
DIFF_NOT_JSON = "{path} is not JSON. Give a course model file (B2)."
DIFF_INVALID = (
    "{path} is not a valid course model ({count} problems, the first at {place}). Build the "
    "model again with the model builder."
)
DIFF_WHOLE_FILE = "the whole file"

ERR_MISSING = "{name} is missing. Give it on the command line, or set {name}: in the --config file."
ERR_UNKNOWN_ARGUMENTS = (
    "{count} argument(s) were not understood, so nothing was run. Unknown option names: {names}. "
    "Values are not repeated. Use --help to see the options of the command."
)
ERR_BOTH_MODES = (
    "--dry-run and --check cannot be used together (also when one of them comes from the "
    "--config file). Use one of them."
)
ERR_AS_OF = "--as-of must be a real date written YYYY-MM-DD, for example 2026-12-03."
ERR_CONFIG_READ = (
    "The --config file {path} could not be read ({reason}). Give a UTF-8 YAML file whose keys "
    "are option names: {keys}."
)
ERR_CONFIG_SHAPE = (
    "The --config file {path} must be a YAML mapping of option names: {keys}."
)
ERR_CONFIG_UNKNOWN = "The --config file {path} has an unknown key: {key}. Keys allowed for this command: {keys}."
ERR_CONFIG_TYPE = "The --config file {path}: the key {key} must be {expected}."
EXPECTED_BOOL = "true or false"
EXPECTED_TEXT = "text"
REASON_NOT_UTF8 = "not UTF-8 text"
REASON_BAD_YAML = "not valid YAML{place}"
REASON_PLACE = ", line {line}"
REASON_REPEATED_KEY = "it repeats the key {key}"
ERR_EMPTY = "{name} is empty. Give it a value, or leave it out."
ERR_UNEXPECTED = (
    "The command stopped on an unexpected error ({kind}), so nothing was checked or changed. "
    "Report it with the command you ran."
)


REASON_TOO_LARGE = "the file is too large (more than {limit} bytes)"
REASON_ALIAS = "the file uses a YAML alias (*name); write the value out instead"

ERR_EXPECT_READ = (
    "Cannot read the role expectations {path}: {reason}. Correct the file."
)
ERR_EXPECT_FIELD = "Role expectations {path}: {field}: {problem}. Correct the file."
ERR_EXPECT_UNCOVERED = (
    "Role expectations {path}: the role {role} has no {kind} entry for the {screen} screen. "
    "Every role needs both kinds on every screen (PRD FR-C-07)."
)
ERR_EXPECT_BOTH = (
    "Role expectations {path}: the role {role} on the {screen} screen lists one text in both "
    "must_see and must_not_see. Keep it in one."
)
EXPECT_TOP_LEVEL = "top level"
EXPECT_UNKNOWN_KEY = "unknown key: {keys}"
EXPECT_MISSING_KEY = "missing key: {keys}"
EXPECT_BAD_VALUE = "the value is not allowed here (rule '{rule}')"

REPORT_HEADER = "Course checker {version}: {kind} {name}, run date {run_date}"
REPORT_ERRORS = "Errors ({count})"
REPORT_WARNINGS = "Warnings ({count})"
REPORT_NOT_CHECKED = "Not checked ({count})"
REPORT_ENTRY = "  {rule}  {text}"
REPORT_WHERE = "         Where: {where}"
REPORT_FIX = "         Fix: {hint}"
REPORT_ERROR_WORD = "error"
REPORT_WARNING_WORD = "warning"
REPORT_SKIPPED = "{count} not checked"
REPORT_EXPLAINED = (
    "Unreachable because of another finding ({count}), not counted as errors:"
)
ERR_INPUT_MISSING = "{path} does not exist. Name an existing course package folder or a .mbz backup file."
ERR_INPUT_KIND = (
    "{path} is neither a course package folder nor a .mbz backup file. "
    "Name one of them."
)
ERR_LIMIT = (
    "{name} must be a whole number above zero, for example {example}. "
    "Correct it (see .env.example) and run the command again."
)
ERR_NO_TIMEZONE = (
    "{name} is not set. Set it to the site's time-zone name, for example Asia/Kolkata "
    "(see .env.example), and run the command again."
)
B1_FINDING = "{message} ({rule})"
CK_B1 = "The package failed B1 validation, so no rule judged it."
CK_NOT_BUILT = "This rule is not built yet, so it did not run."
CK_UNRESOLVED = (
    "The unlock condition names '{name}', which is not an activity of this package, so "
    "it could not be followed."
)
REPORT_UNPLACED = "A result of {rule} cannot be placed in the report. This is a defect of the checker: report it."

# --- The test-account script (checker.accounts, FR-C-06). Never format the address or a password in.
ACCOUNTS_HELP = "Create, check or remove the fixed test accounts of the role tests."
ACCOUNTS_HELP_REMOVE = "delete the accounts this script created, and no other"
ACCOUNTS_PLAN_CREATE = (
    "Would create these test accounts where missing: {names}. Nothing was changed."
)
ACCOUNTS_PLAN_REMOVE = "Would delete these test accounts: {names}. Nothing was changed."
ACCOUNTS_NONE = "none"
ACCOUNTS_NO_VARIABLE = "Set the environment variable {name} and run the command again."
ACCOUNTS_BAD_ADDRESS = "{name} must be the lab site's address, starting with http:// or https://, with no user name, password or query in it."
ROLES_ARTEFACT_IN_REPOSITORY = (
    "{name} points inside the repository. Screenshots and results must stay outside it: "
    "choose another path."
)
ACCOUNTS_IN_REPOSITORY = "{name} points inside the repository. Passwords must stay outside it: choose another path."
ACCOUNTS_PLAIN_HTTP = "Note: the site uses plain http, so passwords are not encrypted on the way. Test accounts only."
ACCOUNTS_BAD_RECORD = "The record file {path} cannot be read as this script wrote it. Restore it, or delete the test accounts in Moodle by hand and remove the file."
ACCOUNTS_PRESENT = "{name}: already there, nothing to do."
ACCOUNTS_CREATED = "{name}: created and can sign in."
ACCOUNTS_READY = "{name}: ready."
ACCOUNTS_MISSING = "{name}: missing or cannot sign in."
ACCOUNTS_REMOVED = "{name}: deleted."
ACCOUNTS_LEFT = "{name}: left alone, because the recorded password does not sign in. Look in Moodle's user list; if it is not there, remove its entry from {path}."
ACCOUNTS_RECORDED = "Accounts still recorded: {count}."
ACCOUNTS_FOREIGN = "{name} already exists and was not made by this script. It was not touched. Ask who made it before removing it in Moodle."
ACCOUNTS_CHANGED = "{name} exists but the recorded password does not work. Delete it in Moodle by hand, then run this again."
ACCOUNTS_NO_SIGN_IN = "{name} was created but cannot sign in. Look at the user in Moodle (for example a forced password change)."
ACCOUNTS_NOT_GONE = (
    "{name} can still sign in after deleting. Look in Moodle's user list."
)
ACCOUNTS_NO_USER_ID = (
    "{name} signed in but the page gave no user id. Nothing was deleted; report this."
)
ACCOUNTS_FORM_REFUSED = "Moodle did not accept the new-user form for {name}. Create nothing by hand; report which field shows an error."
ACCOUNTS_NO_CONFIRMATION = "The delete page for {name} did not look as expected, so nothing was deleted. Delete it in Moodle by hand and report this."
ACCOUNTS_NOT_ADMIN = (
    "This account cannot open the new-user page. Sign in with an administrator account."
)
ACCOUNTS_SIGN_IN_NOW = "Sign in as administrator in the browser window that opened. The script waits up to 10 minutes."
ACCOUNTS_NO_PLAYWRIGHT = (
    "Playwright is not installed. See modules/checker/README.md, 'Test accounts'."
)
ACCOUNTS_NO_BROWSER = "The browser could not start ({kind}). If Chromium is not installed, run 'playwright install chromium' (see modules/checker/README.md, 'Test accounts')."
ACCOUNTS_STEP_FAILED = "The browser step '{step}' failed ({kind}). Nothing else was tried. Report this step."
ACCOUNTS_STOPPED = "Stopped. Run with --check to see what exists."


# --- Role tests (checker.roles, FR-C-06). Never format the address or a password in.
ROLES_NO_ACCOUNT = "The test account {name} is not recorded. Run `python -m checker.accounts` first (see modules/checker/README.md, 'Test accounts')."
ROLES_CANNOT_SIGN_IN = "The test account {name} cannot sign in. Run `python -m checker.accounts --check` and fix it as that command says."
ROLES_STEP_FAILED = "the browser step '{step}' failed ({kind})"
ROLES_PASS = "pass"
ROLES_FAIL = "FAIL"
ROLES_ERROR = "ERROR"
ROLES_TITLE = "Role tests on Moodle 5.3, course {course}"
ROLES_PROBLEM = "{role}, {profile}: {problem}"
ROLES_MUST_SEE = "'{text}' should be visible but is not"
ROLES_MUST_NOT = "'{text}' should not be on the page but is"
ROLES_NOT_PROVEN = "Not proven: no page of this run showed '{text}', so \"nobody sees it\" proves nothing. Check its spelling in the expectations file."
ROLES_SUMMARY = (
    "{total} checks: {passed} passed, {failed} failed, {errors} errors, {unproven} not proven. "
    "Run {run_id}. Screenshots of failures and results.json are in the role-runs folder of "
    "CHECKER_ARTEFACT_DIR; remove them with `checker runs delete {run_id}`."
)
ROLES_CHECK_RECORDED = "{name}: recorded."
ROLES_CHECK_MISSING = "{name}: not recorded. Run `python -m checker.accounts`."
ROLES_CHECK_SITE_OK = "The lab site answers."
ROLES_CHECK_SITE_DOWN = (
    "The lab site does not answer. Check CHECKER_MOODLE53_URL and the network."
)
ROLES_CHECK_NOTE = (
    "Nothing was signed in. `python -m checker.accounts --check` tests the accounts."
)
RUNS_BAD_ID = "A run id looks like roles-20261209T101500Z-1a2b3c."
RUNS_NONE = "No stored run has the id {run_id}. Nothing was deleted."
RUNS_DELETED = "Deleted the stored run {run_id}."
RUNS_STILL = "The stored run {run_id} is still kept."
RUNS_GONE = "The stored run {run_id} is not kept."

# --- Trust for the lab's certificate authority (checker.lab_tls). Never format the path in.
TLS_NO_FILE = "{name} is set, but no file exists there. Give the path of the CA file the guide sent you."
TLS_BAD_FILE = "The file named by {name} holds no certificate. Give the path of the CA file the guide sent you."

# --- The integration harness (checker.integration, FR-C-08). Never format the address in.
HELP_BACKUP = "the .mbz backup the harness restores into a new course"
HELP_BUILD_ID = "the id of the Course Studio build that made the backup; writes restore-<id>-5.3.json"
INTEGRATION_BAD_BUILD_ID = (
    "--build-id must be 1 to 64 letters, digits, dots, dashes or underscores, "
    "and start with a letter or digit; use the id on the Studio build page"
)
STAGE_BUILD_RESTORED = (
    "The Studio build restored on Moodle 5.3. The result is in {file}."
)
STAGE_BUILD_FAILED = (
    "The Studio build did not restore on Moodle 5.3. The result is in {file}."
)
RESTORE_REJECTED = "Moodle refused the backup at the step '{step}'."
STAGE_BUILD_UNDECIDED = (
    "The harness could not finish the restore, so Moodle has not said whether the build is good. "
    "No result file was written and Studio keeps the build pending. Run the harness again."
)
INTEGRATION_NO_BACKUP = "Give the backup to restore with --backup <file.mbz>."
INTEGRATION_BAD_TIMEOUT = "{name} must be a whole number of seconds above 0."
INTEGRATION_BAD_ID = "A run id looks like integration-20261211T101500Z-1a2b3c."
INTEGRATION_BAD_RECORD = "The run record {path} cannot be read as the harness wrote it. Nothing was deleted; check the course list in Moodle."
INTEGRATION_TITLE = "Integration run {run_id} on Moodle 5.3"
INTEGRATION_STAGE = "{name}: {status}. {detail}"
INTEGRATION_RESULT = "Result: {result}. Delete what this run made with `checker integration --undo {run_id}`."
INTEGRATION_LEFT = "Course {name} of run {run_id} is not deleted yet."
INTEGRATION_NOT_FOUND = "No course {name} was found. Check the course list in Moodle."
INTEGRATION_DELETED = "Deleted the course {name}."
INTEGRATION_BY_HAND = (
    "Course {name} was not deleted: {reason}. Run --undo again, or delete it in Moodle."
)
INTEGRATION_NO_COURSE_ID = (
    "the restore completed, but no course with the new short name was found"
)
INTEGRATION_WRONG_DELETE_PAGE = (
    "the delete page did not name this course, so nothing was deleted"
)
STAGE_BUILD = (
    "No Course Studio build was named, so the given backup is used as it is. "
    "Give --build-id <id> to report a Studio build."
)
STAGE_CHECK_SAMPLE = "B8.2 sample package"
STAGE_CHECK_BUILD = "Studio backup"
STAGE_CHECK = (
    "{subject}: {errors} errors, {warnings} warnings, {not_checked} not checked. "
    "See check.json."
)
STAGE_COURSE = "Course {name}."
STAGE_ENROLLED = (
    "Learner as Student, mentor as Teacher; the non-member is not enrolled."
)
STAGE_ROLE_RUN = "Role run {run}."
STAGE_SCREENSHOT = "See failure.png and failure-controls.txt in the run folder."
STAGE_AFTER_FAILURE = "The {name} stage failed."
SMOKE_NOT_SET = "Set {name} to the command that runs this smoke test."
SMOKE_NO_COURSE = "No course was restored for this test to use."
SMOKE_TIMED_OUT = "The smoke test did not finish within {seconds} seconds. It may have left test data behind."
SMOKE_NOT_STARTED = "The command in {name} could not be started. Check the setting."
SMOKE_UNREADABLE = (
    "The command ended with code {code} and no result that agrees with it. "
    "Run it by hand to see why."
)
SMOKE_ON_COURSE = "Ran on course {course}. "
SMOKE_SEE = "See {file}."
SMOKE_NOT_SAVED = "The result held the session, so it was not saved."


ERR_REFERENCE = "{path} is not a template course model that can be read. Give a B2 course model (.json)."

WEB_SESSION_ENDED = (
    "Your session has ended. Open the course checker again from your course."
)
WEB_SESSION_WRONG_TOOL = (
    "This session belongs to another tool. Open the course checker from your course."
)
WEB_NOT_ALLOWED = (
    "Only a mentor or an administrator of the course can use the course checker."
)
WEB_GATEWAY_NOT_SET_UP = "The sign-in gateway does not know the course checker. Ask your administrator to set it up."
WEB_GATEWAY_UNAVAILABLE = (
    "Your session cannot be checked now. Try again in a few minutes."
)
WEB_GATEWAY_BAD_ANSWER = (
    "The sign-in gateway gave an answer that cannot be used. Tell your administrator."
)
WEB_CSRF_REFUSED = (
    "This upload was not accepted because it could not be confirmed as yours. "
    "Reload the page and upload again."
)
WEB_LENGTH_REQUIRED = (
    "The upload did not say how large it is. Upload the file from the page."
)
WEB_UPLOAD_UNREADABLE = (
    "The upload could not be read. Choose one .mbz backup and upload it again."
)
WEB_UPLOAD_MISSING = "No file was received. Choose a .mbz backup and upload again."
WEB_RUN_NOT_FOUND = (
    "This check does not exist in your course. Open the list of checks and choose one."
)
WEB_STORAGE_UNAVAILABLE = "Nothing was saved. Try again in a few minutes."
WEB_INTERNAL_ERROR = (
    "Something went wrong. Try again, and tell your administrator if it repeats."
)
WEB_SETTING_MISSING = "{name} is not set. Set it in the environment and start again."
WEB_SETTING_ADDRESS = (
    "{name} must start with http:// or https://. Fix it and start again."
)
WEB_SETTING_NUMBER = "{name} must be a whole number above zero. Fix it and start again."
WEB_SETTING_FOLDER = "{name} is not a folder. Create it, then start again."
# Stored runs (checker/runs.py)
RUN_KIND = (
    "Only a course package or a .mbz backup can be checked. Choose one of the two."
)
RUN_NAME = (
    "The input name must be a file name of at most 255 characters, without folders, line breaks or "
    "hidden characters. Rename the file and try again."
)
RUN_RESULTS = "A successful run needs results that can be written as JSON."
RUN_LIMIT = "Ask for between 1 and {limit} runs."
RUN_UPLOAD = "The upload reference must be a plain file name inside CHECKER_UPLOAD_DIR."
RUN_OWNER = "A web run needs the issuer, the course and the user of the LTI session."
RUN_NOT_RUNNING = (
    "Run {run_id} is not running, so it cannot be ended. Reload its status."
)
BACKUP_UNREADABLE = (
    "This file is not a readable Moodle course backup (.mbz). Make a new course backup in "
    "Moodle and try again."
)
BACKUP_UNSAFE = (
    "The backup holds an unsafe entry (a link, a path outside the backup or a repeated file), "
    "so it was not read. Make a new course backup in Moodle and try again."
)
BACKUP_ENTRIES = (
    "The backup has more than {limit} entries, so it was not read. Check that it is the right "
    "file, or raise CHECKER_MAX_ARCHIVE_ENTRIES."
)
BACKUP_TOO_LARGE = (
    "The backup unpacks to something larger than {limit} bytes, so it was not read. Check that "
    "it is the right file, or raise CHECKER_MAX_UNPACKED_MB."
)
BACKUP_BAD_FILE = (
    "The file {name} inside the backup is missing or cannot be read. Make a new course backup "
    "in Moodle and try again."
)
BACKUP_REPEATED = (
    "The file {name} inside the backup repeats an activity or section number that is already "
    "there. Make a new course backup in Moodle and try again."
)
BACKUP_NO_SECTION = (
    "An activity in the backup belongs to a section the backup does not hold. Make a new full "
    "course backup in Moodle and try again."
)
BACKUP_BAD_MODEL = (
    "The course model made from this backup does not match B2. Report this with the Moodle "
    "version that made the backup."
)

# --- Upload intake (checker/uploads.py). The file name is never formatted into a message.
UPLOAD_NOT_MBZ = (
    "This is not a Moodle course backup. Choose a .mbz file and upload it again."
)
UPLOAD_BAD_NAME = "The file name cannot be used. Rename the file and upload it again."
UPLOAD_EMPTY = "The file is empty. Choose the backup file and upload it again."
UPLOAD_TOO_LARGE = (
    "The file is larger than {limit} MB. Make a backup without user data, or ask the site "
    "administrator to raise CHECKER_MAX_UPLOAD_MB."
)

HELP_TARGET_POINTS = "the course's target for graded points, for a .mbz backup; without it CK-03 is not checked there"
ERR_TARGET = (
    "--target-points must be a number above zero, such as 100. Fix it and run again."
)
ERR_TARGET_PACKAGE = "--target-points is only for a .mbz backup: a package states its own total. Run again without it."

# --- The check worker (checker/worker.py). Never format the database address in.
WORKER_HELP = "Run the queued course checks."
WORKER_HELP_ONCE = "check what is queued now, then stop"
WORKER_ARGUMENTS = (
    "Some arguments were not understood, so nothing was run. They are not repeated here. "
    "Use --help to see the options."
)
WORKER_DRY_RUN = (
    "Dry run: would check each queued run, store its report and delete its upload. "
    "Nothing was read or changed."
)
WORKER_CHECK_OK = "The settings are complete and the checker's run table can be read."
WORKER_NO_VARIABLE = "Set the environment variable {name} and run the command again."
WORKER_NO_FOLDER = (
    "{name} is not a folder. Create it, or correct the setting, and run again."
)
WORKER_DATABASE = "The database could not be used ({error}). Check {name} and that the migrations have run."
WORKER_NO_UPLOAD = "The uploaded file is no longer there. Upload it again."
WORKER_NO_PACKAGES = "A course package cannot be checked here yet. Upload a Moodle backup (.mbz) instead."
WORKER_UNEXPECTED = (
    "The check stopped with an unexpected error, so nothing was checked. Try again, and report "
    "it if it happens again."
)

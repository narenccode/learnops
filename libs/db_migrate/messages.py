"""Every user-facing text of the migration runner (PRD UI-05, UI-07)."""

PROGRAM_HELP = (
    "Apply or revert the LearnOps database migrations (PRD OPS-07). The database is named by the "
    "environment variable DATABASE_URL."
)
HELP_UP = "apply every pending migration: shared first, then each module"
HELP_DOWN = "revert the newest applied migration of one area (the undo of up)"
HELP_STATUS = "list applied and pending migrations"
HELP_AREA = "shared, or a module name such as checker"
HELP_ROOT = "repository root that holds libs/ and modules/ (default: this checkout)"
HELP_DRY_RUN = "print what would change; change nothing"
HELP_CHECK = (
    "read-only status: exit 0 = nothing to do (up: nothing pending; down: nothing applied), "
    "1 = something to do, 2 = error"
)
HELP_CONFIG = (
    "YAML file whose keys are option names (decision 0020); command-line values win"
)

APPLIED = "Applied {label}."
WOULD_APPLY = "Would apply {label}."
NOTHING_PENDING = "Nothing to apply: the database is up to date."
REVERTED = "Reverted {label}."
WOULD_REVERT = "Would revert {label}."
NOTHING_TO_REVERT = "Nothing to revert: no migration of {area} is applied."
STATUS_APPLIED = "applied  {label}"
STATUS_PENDING = "pending  {label}"
CAN_REVERT = "A migration of {area} is applied. `down {area}` would revert {label}."
PENDING_COUNT = "{count} migration(s) pending. Run `python -m db_migrate up`."

ERROR = "Error: {message}"
ERR_NO_URL = (
    "DATABASE_URL is not set. Set it to the PostgreSQL address of the tool database."
)
ERR_UNEXPECTED = (
    "The command stopped on a {kind} error. Check that "
    "PostgreSQL is running, DATABASE_URL is right and the account may change the schema."
)
ERR_FAILED = (
    "{label} failed with a {kind} error and was rolled back. Migrations reported before this "
    "message are done and stay. Fix the cause and run the command again."
)
ERR_BOTH_MODES = "--dry-run and --check cannot be used together. Use one of them."
ERR_CONFIG_READ = (
    "The --config file {path} could not be read. Give a YAML mapping of option names."
)
ERR_CONFIG_UNKNOWN = (
    "The --config file {path} has an unknown key: {key}. Keys allowed: {keys}."
)
ERR_CONFIG_REPEATED = (
    "The --config file {path} sets the key {key} twice. Keep one of them and run again."
)
ERR_CONFIG_TYPE = "The --config file {path}: the key {key} must be true or false."
ERR_BAD_NAME = (
    "{path} is not named NNNN_words.up.sql or NNNN_words.down.sql. Rename it."
)
ERR_NO_DOWN = (
    "{label} has no down file. Every migration must be reversible (PRD OPS-07)."
)
ERR_NO_UP = "{label} has a down file but no up file. Add it or remove the down file."
ERR_TWICE = (
    "Migration number {version:04d} is used twice in {area}. Give one the next number."
)
ERR_GAP = "{label}: expected {expected:04d} as the next number in {area}. Numbers have no gaps."
ERR_CHANGED = (
    "{label} was changed after it was applied. Restore the file and put the change in a new "
    "migration."
)
ERR_UNKNOWN_APPLIED = (
    "The database has migration {area} {version:04d}, which this checkout does not. Use the "
    "version of the code that applied it."
)
ERR_SHARED_IN_USE = "Shared migrations cannot be reverted while these areas are applied: {areas}. Revert them first."

ERR_UNKNOWN_ARGUMENTS = (
    "{count} argument(s) not recognised (option names: {names}). Values are not repeated here. "
    "Run with --help to see the options."
)
NO_NAMES = "none"

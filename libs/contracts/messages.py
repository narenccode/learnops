"""All user-facing text of this library, in one place (root CLAUDE.md §6, PRD UI-05).

Each message says what happened and each hint says what to do next.
"""

from __future__ import annotations

from .report import Location

DOCUMENT_NAME = "course.yaml"


def where(location: Location) -> str:
    """A readable place in a document, e.g. `sections[1].activities[0].idnumber`. The whole
    document is named `course.yaml`, which fits B1 only: B2 callers name it themselves."""
    if not location:
        return DOCUMENT_NAME
    text = ""
    for part in location:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else part
    return text


# --- schema (B1.1; the two MODEL_ strings are for the B2 course model) --------------------------------------------------------------------------

SCHEMA_ERROR = "{where}: {detail}"
SCHEMA_HINT = (
    "Change this value in course.yaml so that it matches the course package schema "
    "(contracts/course-package.v1.schema.json)."
)
MODEL_NAME = "the course model"
MODEL_SCHEMA_HINT = (
    "Change this value in the course model so that it matches the course model schema "
    "(contracts/course-model.v1.schema.json)."
)

# A `pattern` in the B1 schema that fails: (message, hint). The JSON Schema library would print
# the regular expression itself, hundreds of characters for a path (UI-05), so each pattern gets
# words that say what the value must be. contracts.schema maps each pattern to its text.
B1_PATH_NOT_RELATIVE = (
    "{where}: '{value}' is not a path relative to the package folder.",
    "Use a path such as weeks/01-guide.md: forward slashes, no leading slash, no '.' or '..' "
    "part, no empty part, no space, no ?, #, % or backslash, and no URL scheme such as https: "
    "(PRD B1.1, C-08).",
)
B1_IDNUMBER_INVALID = (
    "{where}: '{value}' is not a valid idnumber.",
    "Use lowercase letters and digits separated by single hyphens, for example wk-01-guide "
    "(PRD B1.2 rule 6).",
)
B1_H5P_FILE_NOT_H5P = (
    "{where}: '{value}' does not name a .h5p file.",
    "Use a relative path that ends in a file name with the lowercase extension .h5p, for "
    "example practice/wk-01.h5p (PRD B7).",
)
B1_DATE_NOT_ISO = (
    "{where}: '{value}' is not a date in the form YYYY-MM-DD.",
    "Write the date as YYYY-MM-DD, for example 2026-01-05, or leave it null.",
)
PROTECTED_DEFAULT = (
    "{where}: '{value}' is a protected idnumber and cannot be used in a package."
)
PROTECTED_DEFAULT_HINT = (
    "Remove this item or give it another idnumber. Protected items belong to the template "
    "course and are never generated (PRD B1.4)."
)

# --- idnumbers (B1.2 rule 6, B1.4) ----------------------------------------------------------

DUPLICATE_IDNUMBER = (
    "{where}: the idnumber '{idnumber}' is already used at {first}. "
    "Idnumbers must be unique in the course."
)
DUPLICATE_IDNUMBER_HINT = (
    "Give this section or activity its own idnumber. Idnumbers are unique across the whole "
    "course, sections and activities together."
)
PROTECTED_IDNUMBER = (
    "{where}: '{idnumber}' is a protected idnumber and cannot be used in a package."
)
PROTECTED_IDNUMBER_HINT = PROTECTED_DEFAULT_HINT

# --- unlock rules (B1.2 rule 2) --------------------------------------------------------------

UNLOCK_AFTER_MISSING_FULL = (
    "{where}: this week does not depend on the previous week's task. Every week after the "
    "first must unlock after the previous week's task is submitted."
)
UNLOCK_AFTER_MISSING_FULL_HINT = (
    "Set unlock.after to the idnumber of the previous week's task. A start_date can be added "
    "as well, but it cannot replace unlock.after (PRD B1.2 rule 2)."
)
UNLOCK_AFTER_MISSING_SECTIONS_ONLY = (
    "{where}: this section is not restricted. In sections-only mode every listed section "
    "needs unlock.after, because it is merged into a template course."
)
UNLOCK_AFTER_MISSING_SECTIONS_ONLY_HINT = (
    "Set unlock.after to the idnumber of the activity that must be complete first. It may be "
    "an activity of the template course that is not in this package."
)
UNLOCK_AFTER_NOT_PREVIOUS_TASK = "{where}: '{idnumber}' is not a task (assignment) of the previous week ({previous})."
UNLOCK_AFTER_NOT_PREVIOUS_TASK_HINT = (
    "Set unlock.after to the idnumber of the assignment in the previous week's section "
    "(PRD B1.2 rule 2)."
)

UNLOCK_AFTER_ON_FIRST_SECTION = (
    "{where}: '{idnumber}' cannot be named here. The first week has no earlier task, so "
    "unlock.after must be null."
)
UNLOCK_AFTER_ON_FIRST_SECTION_HINT = (
    "Set unlock.after to null in the first week. Use start_date alone if it should open on a "
    "date (PRD B1.2 rule 2)."
)
UNLOCK_AFTER_FORWARD_REFERENCE = (
    "{where}: '{idnumber}' is an activity of this week or of a later week in this package. A "
    "week can only wait for something that comes before it."
)
UNLOCK_AFTER_FORWARD_REFERENCE_HINT = (
    "Set unlock.after to an activity of the template course or of an earlier week of this "
    "package."
)
UNLOCK_PREVIOUS_TASK_COUNT = (
    "{where}: this week has {count} assignments, and the next week unlocks after its task. "
    "Each week needs exactly one assignment."
)
UNLOCK_PREVIOUS_TASK_COUNT_HINT = (
    "Keep exactly one assignment in this week, so that the next week can name it in "
    "unlock.after (PRD B1.2 rule 2)."
)

WEEK_PAGE_COUNT = (
    "{where}: this week has {count} pages. Each week needs exactly one guide Page."
)
WEEK_PAGE_COUNT_HINT = (
    "Keep exactly one activity of type page in this week; put extra material in a url or label "
    "activity (PRD B1.2 rule 1)."
)
WEEK_TASK_COUNT = "{where}: this week has {count} assignments. Each week needs exactly one task Assignment."
WEEK_TASK_COUNT_HINT = (
    "Keep exactly one activity of type assignment in this week (PRD B1.2 rule 1)."
)
# B1.2 rule 3. Not run by `validate_package` (see `course_rules.check_points_total`).
POINTS_TOTAL_MISMATCH = "{where}: the assignments are worth {points} points in all, but total_points is {total}."
POINTS_TOTAL_MISMATCH_HINT = (
    "Set total_points to {points}, or change the points of the assignments so that they add up "
    "to {total} (PRD B1.2 rule 3)."
)

# --- site time zone (B2) ---------------------------------------------------------------------

TIMEZONE_UNKNOWN = (
    "{where}: {value!r} is not a time zone name that this system knows. Package dates are "
    "converted to 00:00 in this zone."
)
SITE_TIMEZONE_MISSING = (
    "SITE_TIMEZONE is not set. A model built from a course package needs the site time zone to "
    "turn unlock dates into 00:00 in that zone."
)
SITE_TIMEZONE_INVALID = (
    "SITE_TIMEZONE is {value!r}, which is not a time zone name that this system knows."
)
SITE_TIMEZONE_HINT = (
    "Set SITE_TIMEZONE to an IANA name such as Asia/Kolkata (the lab value in .env.example) or "
    "UTC, not an offset such as UTC+5:30. There is no default. Where the system has no time "
    "zone database (Windows), install the pinned tzdata package from requirements.txt."
)

# --- reading a package folder (B1.1) -------------------------------------------------------

COURSE_YAML_MISSING = "The package has no course.yaml."
COURSE_YAML_MISSING_HINT = (
    "Put course.yaml at the top of the package folder (PRD B1.1), then validate again."
)
COURSE_YAML_UNREADABLE = "course.yaml could not be read: {reason}."
COURSE_YAML_UNREADABLE_HINT = (
    "Save course.yaml as UTF-8 and fix the YAML syntax at the place named above."
)
BODY_FILE_MISSING = "{where}: the file '{path}' does not exist in the package."
BODY_FILE_MISSING_HINT = (
    "Add the file at that path, or change 'body' to a file that exists in the package."
)
BODY_NOT_A_FILE = "{where}: '{path}' is a folder, not a file."
BODY_NOT_A_FILE_HINT = "Point 'body' at a Markdown file, not at a folder."
BODY_OUTSIDE_PACKAGE = "{where}: '{path}' leads outside the package folder."
BODY_OUTSIDE_PACKAGE_HINT = (
    "Move the file into the package folder and point 'body' at it. Links that leave the "
    "folder are not allowed."
)

# --- settings -------------------------------------------------------------------------------

CONFIG_BAD_PROTECTED_IDNUMBER = (
    "Protected idnumber {value!r} is not a valid idnumber. Use lowercase ASCII letters and "
    "digits separated by single hyphens, for example 'capstone-gate'."
)
CONFIG_PROTECTED_NOT_A_LIST = (
    "protected_idnumbers must be a collection of idnumbers, for example "
    "frozenset({{'capstone-gate'}}), not {found}. Split a comma-separated setting into "
    "separate idnumbers before passing it."
)
CONFIG_WRONG_TYPE = (
    "config must be a ValidationConfig instance, not {found}. "
    "Pass a ValidationConfig instance, e.g. ValidationConfig(...)."
)
CONFIG_PROTECTED_NOT_TEXT = (
    "Protected idnumber {value!r} is not text. Pass each idnumber as a string, for example "
    "'capstone-gate'."
)

# --- contract examples (example_check.py, validate_examples.py; PRD B.0 rule 1, E1) --------

EX_PLACE_DOCUMENT = "(document)"
EX_SCHEMA_VIOLATION = "{where}: {detail} [{keyword}]"
EX_SCHEMA_VIOLATION_HINT = (
    "Change the example so that it matches the schema. If the schema is wrong instead, change "
    "it only through /contract-change (PRD B.0)."
)
EX_NO_SCHEMAS = "No *.schema.json file was found in {folder}."
EX_NO_SCHEMAS_HINT = (
    "Check that --contracts-dir points at the repository's contracts folder."
)
EX_CONTRACTS_DIR_MISSING = "The contracts folder {folder} does not exist."
EX_CONTRACTS_DIR_MISSING_HINT = "Run the script from a repository checkout, or pass --contracts-dir with an existing folder."
EX_UNREADABLE_SCHEMA = "The schema could not be read: {reason}."
EX_UNREADABLE_SCHEMA_HINT = "Save the schema as UTF-8 JSON and fix the syntax error."
EX_INVALID_SCHEMA = "The file is not a valid JSON Schema: {reason}."
EX_INVALID_SCHEMA_HINT = "Fix the schema so that it passes its meta-schema."
EX_UNRESOLVABLE_REFERENCE = (
    "The schema has a reference that cannot be resolved: {reason}."
)
EX_UNRESOLVABLE_REFERENCE_HINT = (
    "Fix the $ref so that it points at a definition inside this schema (for example "
    "'#/$defs/name'). References to other files are not loaded by this validator."
)
EX_SCHEMA_KEYWORD_NOT_TEXT = (
    "the `$schema` keyword must be a string (a meta-schema URI)"
)
EX_NESTED_TOO_DEEP = "it is nested too deeply"
EX_TOO_DEEP_TO_VALIDATE = (
    "it is nested too deeply for the schema to check, or the schema's references loop"
)
EX_NOT_VALIDATED = "Not validated, because its schema could not be loaded."
EX_NOT_VALIDATED_HINT = "Fix the schema problem reported above, then validate again."
EX_MISNAMED_SCHEMA = (
    "The schema file '{name}' is not named <name>.v<N>.schema.json, so its examples cannot be "
    "found."
)
EX_MISNAMED_SCHEMA_HINT = (
    "Rename it to <name>.v<N>.schema.json: lowercase letters and digits separated by single "
    "hyphens, then .v and a version number without a leading zero (for example "
    "course-package.v1.schema.json)."
)
EX_MISSING_EXAMPLE = (
    "The schema has no example in the folder {folder} or in a file named "
    "{stem}.<suffix>.json, .yaml or .yml."
)
EX_MISSING_EXAMPLE_HINT = (
    "Add at least one valid .json, .yaml or .yml example at the top of that folder, or a file "
    "named <schema name>.<suffix>.json, .yaml or .yml in contracts/examples (PRD B.0 rule 1)."
)
EX_UNREADABLE_EXAMPLE = "The example could not be read: {reason}."
EX_UNREADABLE_EXAMPLE_HINT = (
    "Fix the problem described above: save the example as UTF-8 and use JSON or YAML syntax "
    "(the reason gives a line and column when the parser reports one)."
)
EX_DUPLICATE_KEY = "the key {key!r} appears more than once in the same object"
EX_NOT_STRICT_JSON = "{value} is not valid JSON; write null or a finite number"
EX_ORPHAN_EXAMPLE = "No schema matches this example file, so it is not checked."
EX_ORPHAN_EXAMPLE_HINT = (
    "Name it <schema name>.<suffix>.json, .yaml or .yml for an existing "
    "contracts/<schema name>.schema.json, or remove it. A new schema is added only through "
    "/contract-change (PRD B.0)."
)
EX_ORPHAN_FOLDER = (
    "No schema matches this example folder: contracts/{name}.schema.json does not exist, so "
    "its examples are not checked."
)
EX_ORPHAN_FOLDER_HINT = (
    "Rename the folder after an existing schema, or remove it. A new schema is added only "
    "through /contract-change (PRD B.0)."
)
EX_UNSUPPORTED_FILE = (
    "This file is not a .json, .yaml or .yml example, so it is not checked."
)
EX_UNSUPPORTED_FILE_HINT = (
    "Examples are .json, .yaml or .yml files. Move a supporting file into a subfolder (such as "
    "weeks/), which this validator does not check, or remove it."
)
EX_LINE_WITH_SCHEMA = "FAIL {target} (schema {schema}): {message}"
EX_LINE = "FAIL {target}: {message}"
EX_LINE_HINT = "     next: {hint}"
EX_LINE_OK = "OK {example} (schema {schema})"
# "found", not "checked": it includes examples whose schema could not be loaded (not validated).
EX_SUMMARY = (
    "{examples} examples found, {schemas} schemas: {passed} passed, {failed} failed, "
    "{not_validated} not validated; {problems} problems found."
)

# --- rules that did not run -----------------------------------------------------------------

NOT_CHECKED_HINT = "Check this by hand until the validator supports it."

# Reported when the structure is invalid: the course-level rules need a sound structure. The
# text names no rule, so that it stays true as more course-level rules are implemented.
CROSS_RULES_NOT_CHECKED = (
    "The course-level rules did not run because course.yaml could not be checked."
)
CROSS_RULES_NOT_CHECKED_HINT = (
    "Fix the errors listed above. The course-level rules run once course.yaml is valid."
)
# Same code as the held rule below, for a package whose body check did not run.
BODY_FILES_NOT_CHECKED_YET = (
    "Not checked: that the file named by each body exists. This check runs once "
    "course.yaml is valid."
)

# Rules that are not implemented yet. Each is (code, PRD rule, what is not checked). They are
# listed in every report so that "no errors" is not read as "fully checked".
HELD_RULES: tuple[tuple[str, str, str], ...] = (
    (
        "points_total_not_checked",
        "B1.2 rule 3",
        "Not checked: graded points across the course sum to total_points.",
    ),
    (
        "unlock_completion_not_checked",
        "B1.2 rule 5",
        "Not checked: completion tracking is on for every activity used in an unlock rule.",
    ),
    (
        "idnumber_reuse_not_checked",
        "B1.2 rule 6",
        (
            "Not checked: that an idnumber is never reused for a different activity. This "
            "needs the previous version of the package, which one course.yaml cannot supply. "
            "Uniqueness within this package is checked."
        ),
    ),
    (
        "body_files_not_checked",
        "B1.1",
        "Not checked: that the file named by each body exists. This needs the package folder, which a parsed course.yaml does not carry. validate_package checks it.",
    ),
    (
        "marking_table_not_checked",
        "B1.3",
        "Not checked: the marking table in each assignment body (format and points).",
    ),
    (
        "check_vocabulary_not_checked",
        "B1.3",
        "Not checked: the allowed values of the marking table's Check column.",
    ),
    (
        "protected_section_not_checked",
        "B1.4",
        "Not checked: that no section uses the protected section number.",
    ),
    (
        "h5p_files_not_checked",
        "B7",
        "Not checked: that the .h5p file named by each h5p activity exists or is valid, or which content type it holds. Interactive video (lab demonstrations only) is therefore not checked either.",
    ),
)


# --- B6.2 lesson files: chapters.json, slides.json, cues.json -------------------------------


def lesson_file_where(filename: str, location: Location) -> str:
    """A readable place in a lesson file, e.g. `chapters.json[2].end`."""
    text = filename
    for part in location:
        text += f"[{part}]" if isinstance(part, int) else f".{part}"
    return text


LESSON_FILE_SCHEMA_ERROR = "{where}: {detail}"
LESSON_FILE_SCHEMA_HINT = (
    "Change this value so that {filename} matches contracts/{schema}. "
    "It must be a JSON array, as PRD B6.2 describes."
)

TIME_NOT_FINITE = "{where}: {value} is not a finite number of seconds."
TIME_NOT_FINITE_HINT = "Use a number of seconds such as 95.5 (PRD B6.2)."

CHAPTER_END_NOT_AFTER_START = (
    "{where}: the chapter ends at {end} s, which is not after its start at {start} s."
)
CHAPTER_END_NOT_AFTER_START_HINT = "Make end greater than start."
CHAPTER_NOT_IN_ORDER = (
    "{where}: this chapter starts at {start} s, before the previous chapter starts at "
    "{previous} s."
)
CHAPTER_NOT_IN_ORDER_HINT = "List the chapters in ascending order of start."
CHAPTER_OVERLAP = (
    "{where}: this chapter starts at {start} s, before an earlier chapter ends at "
    "{previous_end} s."
)
CHAPTER_OVERLAP_HINT = (
    "Start the chapter at or after the end of every earlier chapter. A gap between chapters is "
    "allowed."
)

TIME_BEYOND_DURATION = (
    "{where}: {value} s is after the end of the lesson at {duration} s (duration_s in "
    "lesson.json)."
)
TIME_BEYOND_DURATION_HINT = (
    "Use a time that is not after duration_s, or correct duration_s in lesson.json."
)

# What a lesson-file report does not check, so that "no errors" is not read as "fully checked".
# Each is (code, PRD rule, text).
LESSON_FILE_HELD_DURATION: tuple[str, str, str] = (
    "duration_not_checked",
    "B6.2",
    "Not checked: that every time is within duration_s. That value is in lesson.json, "
    "another file. check_within_duration does it.",
)
LESSON_FILE_HELD_FILES: tuple[str, str, str] = (
    "files_not_checked",
    "B6.2",
    "Not checked: that the files named here exist in the lesson folder.",
)
LESSON_FILE_HELD_H5P: tuple[str, str, str] = (
    "h5p_activities_not_checked",
    "B6.2, B7",
    "Not checked: that an h5p ref is the idnumber of an activity in the course.",
)
LESSON_FILE_HELD_URL: tuple[str, str, str] = (
    "url_allow_list_not_checked",
    "B6.2, FR-X-12",
    "Not checked: that a url is allowed by the player's configuration. The player checks it.",
)

LESSON_FILE_SEE_SCHEMA = "The rule is in contracts/{schema}."

# A `pattern` that fails in a lesson file: (message, hint). Each says what the value must be.
PATH_NOT_RELATIVE = (
    "{where}: '{value}' is not a path relative to the lesson folder.",
    "Use a path such as images/diagram.png: forward slashes, no leading slash, no '.' or '..' "
    "part, no empty part, no space, no ?, #, % or backslash, and no URL scheme such as https:.",
)
THUMB_NOT_IN_SLIDES = (
    "{where}: '{value}' is not a thumbnail path: it must start with slides/ and end in .jpg, "
    "with at least one character before the lowercase extension.",
    "Use a path such as slides/001.jpg, relative to the lesson folder.",
)
URL_NOT_HTTPS = (
    "{where}: '{value}' is not an https address with a host.",
    "Use an address such as https://example.org/page: the https scheme, a host, an optional "
    "numeric port, no user name or password, no @ before the path and no backslash.",
)
H5P_REF_NOT_IDNUMBER = (
    "{where}: '{value}' is not an activity idnumber.",
    "Use the idnumber of the H5P activity in course.yaml: lowercase letters and digits "
    "separated by single hyphens, for example wk-01-quiz (PRD B1.2).",
)
TEXT_IS_BLANK = (
    "{where}: the text is blank.",
    "Write at least one character that is not a space.",
)


# --- the B1.3 marking table: Check cell and table reader (marking_table.py) ---------------------------------------------------------------------
# Each is (message, hint). Placeholders are filled in by marking_table.py.

CHECK_EMPTY = (
    "The Check cell has an empty check: a ';' with nothing before it, after it or between two of them.",
    "Remove the extra ';', or write the check that belongs there (PRD B1.3).",
)
CHECK_UNKNOWN = (
    "The Check cell names {check!r}, which is not a check.",
    "Use one of: {known}. Names are lowercase and case-sensitive, and nothing may stand between "
    "the name and the ':'.",
)
CHECK_ARGUMENT_MISSING = (
    "The check '{check}' needs an argument after ':' and has none.",
    "Write it as {example}.",
)
CHECK_WORD_COUNT = (
    "The word_count argument {argument!r} is not a whole number of at least 1 written with the "
    "digits 0 to 9.",
    "Write word_count: followed by the minimum number of words, for example word_count:200 (no "
    "sign, space, underscore or decimal point).",
)
CHECK_HTTP_OK = (
    "The http_ok argument {argument!r} is not a field a submission has: v1 has only demo_url.",
    "Write http_ok:demo_url.",
)
CHECK_SECTIONS_EMPTY = (
    "readme_sections has an empty list of sections.",
    "List at least one README section, for example readme_sections:Setup,Usage.",
)
CHECK_SECTIONS_NAME = (
    "readme_sections has an empty section name in {argument!r}.",
    "Remove the extra ',' or write the name that belongs there. A name cannot contain ',' or ';'.",
)

TABLE_SEVERAL = (
    "The body has more than one marking table, or a marker without its pair.",
    "Keep one table between <!-- marking-table v1 --> and <!-- /marking-table -->. An example table "
    "in the text still counts, so show it without the markers.",
)
TABLE_END_WITHOUT_START = (
    "The body has the line <!-- /marking-table --> without a <!-- marking-table v1 --> before it.",
    "Put <!-- marking-table v1 --> on its own line before the table.",
)
TABLE_NOT_CLOSED = (
    "The marking table starts but never ends.",
    "Add the line <!-- /marking-table --> after the last row.",
)
TABLE_NO_HEADER = (
    "The marking table is empty: it has no header line.",
    "Write the header | Criterion | Points | Full marks when | Check | (PRD B1.3).",
)
TABLE_BAD_HEADER = (
    "The first line of the marking table is not the header | Criterion | Points | Full marks when | Check |.",
    "Use exactly those four column names, in that order, with a | at each end.",
)
TABLE_BAD_SEPARATOR = (
    "The second line of the marking table is not the separator line |---|---|---|---|.",
    "Write four cells of three or more '-' and nothing else, for example |---|---|---|---|. "
    "Alignment colons are not used in v1.",
)
TABLE_NO_CRITERIA = (
    "The marking table has a header but no criterion rows.",
    "Add at least one row, and make the Points add up to the assignment's points.",
)
TABLE_UNEXPECTED_LINE = (
    "Criterion row {row} is not a table row: a blank line or text between the rows is not allowed.",
    "Keep only the header, the separator and one line per criterion between the two markers. Put "
    "other text before or after the table.",
)
TABLE_NOT_A_ROW = (
    "Criterion row {row} does not start and end with '|'.",
    "Write each row as | Criterion | Points | Full marks when | Check |.",
)
TABLE_WRONG_CELLS = (
    "Criterion row {row} has {count} cells; it needs exactly 4.",
    "Write the four cells Criterion, Points, Full marks when and Check. A '|' inside a cell cannot "
    "be escaped in v1, so avoid it.",
)
TABLE_EMPTY_CRITERION = (
    "Criterion row {row} has no criterion name.",
    "Write the name of the criterion in the first cell.",
)
TABLE_BAD_POINTS = (
    "Criterion row {row} has the points {points!r}, which is not a whole number written with the digits 0 to 9.",
    "Write the points as a whole number such as 4 (no sign, decimal point or space inside).",
)
TABLE_POINTS_TOO_LONG = (
    "Criterion row {row} has {digits} digits of points; v1 allows at most {limit} digits.",
    "Write the points as a whole number of at most {limit} digits, such as 4.",
)
TABLE_INVALID_CHECK = (
    "Criterion row {row}: {detail}",
    "{hint}",
)

# --- the marking table as HTML (marking_table_html.py, FR-S-04) ---------------------------------

TABLE_RENDER_NO_TABLE = (
    "The assignment body has no marking table.",
    "Add the table between <!-- marking-table v1 --> and <!-- /marking-table --> (PRD B1.3).",
)
TABLE_POINTS_MISMATCH = (
    "The marking table points add up to {total}; the assignment is worth {points}.",
    "Change the Points in the table or the assignment's points so that they match.",
)
HTML_UNREADABLE = (
    "The HTML could not be read.",
    "Build the course again from its package, or repair the HTML of the assignment description.",
)
HTML_SEVERAL = (
    "The description has more than one marking table.",
    'Keep one table with data-marking-table="v1" in the assignment description.',
)
HTML_UNKNOWN_VERSION = (
    "The marking table has a version this tool does not read.",
    'Use a table with data-marking-table="v1".',
)
HTML_ATTRIBUTE_MISSING = (
    'The description has the marking-table comment, but no table with data-marking-table="v1".',
    "The table was probably retyped in the editor. Build the course again from its package.",
)
HTML_NOT_CLOSED = (
    "The marking table starts but never ends.",
    "Add the closing </table> tag, or build the course again from its package.",
)
HTML_BAD_HEADER = (
    "The first row of the marking table is not Criterion, Points, Full marks when, Check.",
    "Use exactly those four column names, in that order.",
)
HTML_WRONG_CELLS = (
    "Criterion row {row} has {count} cells; it needs exactly 4.",
    "Keep the four cells Criterion, Points, Full marks when and Check, and remove empty rows.",
)
HTML_MERGED_CELLS = (
    "Criterion row {row} has merged cells.",
    "Split the cells so that each row has four separate cells.",
)
HTML_UNEXPECTED_TEXT = (
    "The marking table has text outside its cells.",
    "Move the text into a cell, or out of the table.",
)
HTML_FOOTER_ROW = (
    "The marking table has a row in its footer.",
    "Remove the footer row, such as a total. The points are added up automatically.",
)
HTML_NESTED_TABLE = (
    "The marking table has another table inside it.",
    "Remove the inner table and write its text in the cell.",
)

MEDIA_REFS_FORMAT = (
    "The body format must be one of: {formats}. Pass 'markdown' or 'html'."
)

"""User-facing messages of the grading module, all in one place (PRD UI-05, UI-07).

A message never repeats a learner's text: it may hold personal data or a secret pasted by mistake.
"""

from __future__ import annotations

from typing import Final

NOT_DEFINED_HTML_ELEMENT: Final = (
    "The online text uses HTML other than paragraphs and line breaks, which the submission rules "
    "(B1.5) do not define yet, so it was not read. Grade this submission in Moodle."
)
NOT_DEFINED_CHARACTER_REFERENCE: Final = (
    "The online text holds an HTML character reference (such as &amp;), which the submission rules "
    "(B1.5) do not define yet, so it was not read. Grade this submission in Moodle."
)
NOT_DEFINED_REPORT_FILE_SPACE: Final = (
    "The report file holds a no-break space, which the word-count rule (B1.3) does not define for "
    "files yet, so it was not read. Grade this submission in Moodle."
)
UNKNOWN_ONLINETEXT_FORMAT: Final = (
    "The online text format must be 'plain' or 'html'. Pass the format Moodle gave."
)

# --- the grading command line (PRD OPS-05, UI-05) -------------------------------------------------

PROGRAM_HELP: Final = (
    "LearnOps grading assistant (Release 4). Only `fetch` exists so far."
)
FETCH_HELP: Final = (
    "Read a course's assignments and submissions from Moodle. --dry-run lists what a fetch would "
    "take; --check tests that Moodle answers. Without either, it queues a fetch job for the fetch "
    "worker (python -m grading.worker fetch), which stores what it reads."
)
HELP_SITE: Final = "The Moodle site: moodle53 (LearnOps supports Moodle 5.3 only)."
HELP_SHORTNAME: Final = "The course's short name in Moodle."
HELP_DRY_RUN: Final = (
    "Read Moodle and list what a fetch would take; nothing is stored or sent."
)
HELP_CHECK: Final = (
    "Test that Moodle answers: exit 0 if OK, 1 if the course is not found."
)
HELP_CONFIG: Final = "A YAML file with the options above as keys (decision 0020)."
ERR_USAGE: Final = "{detail} Run `python -m grading fetch --help` for the options."
ERR_MISSING: Final = (
    "--{name} is required, on the command line or in the --config file."
)
ERR_BAD_SITE: Final = "--site must be one of: {sites}."
ERR_BLANK: Final = "--{name} must not be blank."
ERR_BOTH_MODES: Final = "--dry-run and --check cannot be used together; choose one."
FETCH_NO_DATABASE: Final = (
    "Queuing a fetch needs the grading database: set GRADING_DATABASE_URL. Nothing was queued. "
    "Use --dry-run to see what a fetch would take, or --check."
)
FETCH_DATABASE_DOWN: Final = (
    "The grading database did not answer ({kind}), so nothing was queued. Try again, or check "
    "GRADING_DATABASE_URL."
)
FETCH_QUEUED: Final = (
    "Queued fetch job {id} for course {course_id} ({shortname}) on {site}. Start the worker to "
    "run it: python -m grading.worker fetch. Undo: before it runs, set the job's status to "
    "'cancelled' (see the module README)."
)
FETCH_ALREADY_QUEUED: Final = (
    "A fetch of course {course_id} on {site} is already {status} (job {id}); "
    "nothing new was queued."
)
ERR_COURSE_NOT_FOUND: Final = (
    "The course was not found, or the service account cannot see it. Check the short name and "
    "that the service account is enrolled in the course."
)
ERR_UNEXPECTED: Final = (
    "The command stopped on an unexpected error ({kind}). Nothing was stored. Report it with the "
    "command you ran."
)
CONFIG_UNREADABLE: Final = (
    "The --config file could not be read as UTF-8 text. Its keys are: {keys}."
)
CONFIG_NOT_YAML: Final = "The --config file is not valid YAML. Write one `key: value` per line; keys: {keys}."
CONFIG_NOT_MAPPING: Final = (
    "The --config file must hold `key: value` lines. Its keys are: {keys}."
)
CONFIG_UNKNOWN_KEY: Final = (
    "The --config file has a key that is not an option. Use only: {keys}."
)
CONFIG_WRONG_TYPE: Final = (
    "The --config key {key} has the wrong type. Use text for site and course-shortname, and true "
    "or false for dry-run and check."
)
CONFIG_REPEATED_KEY: Final = "The --config file names a key twice. Keep one."
CHECK_OK: Final = (
    "OK: Moodle answered. Course found; {assignments} assignments, {to_grade} to grade, "
    "{submissions} submissions to grade."
)
TABLE_FIX: Final = "Fix the marking table in Course Studio or Moodle, then fetch again."
DRY_RUN_HEADER: Final = "Dry run: Moodle was read; nothing is stored, sent or changed."
DRY_RUN_COURSE: Final = (
    "Course {course_id} ({shortname}): {assignments} assignments, {to_grade} to grade, "
    "{submissions} submissions to grade."
)
DRY_RUN_ASSIGNMENT: Final = 'Assignment cmid {cmid} "{name}": {status}.'
DRY_RUN_TABLE: Final = "  marking table: {criteria} criteria, {points} points"
DRY_RUN_TABLE_TOTAL: Final = (
    "  marking table: {criteria} criteria, {points} points; the assignment's maximum grade in "
    "Moodle is {max_grade}. " + TABLE_FIX
)
DRY_RUN_TABLE_PROBLEM: Final = (
    "  marking table: not in the exact form ({code}{where}). " + TABLE_FIX
)
DRY_RUN_TABLE_ROW: Final = ", criterion row {row}"
DRY_RUN_SUBMISSION: Final = "  learner {user_id}, attempt {attempt}: {status}{parts}"
DRY_RUN_FOOTER: Final = (
    "Suspended learners are not listed: Moodle leaves their rows out. A dry run stores nothing; "
    "a fetch without --dry-run queues the fetch worker, which stores."
)
STATUS_TEXT: Final = {
    "to_grade": "to grade",
    "team_submission": "skipped, team submission (not graded by this tool; grade it in Moodle)",
    "not_points": "skipped, not a points grade (a Scale assignment is graded in Moodle)",
    "no_grade": "skipped, the assignment has no grade",
    "description_hidden": "skipped, Moodle does not show its description yet",
    "workflow_off": "skipped, marking workflow is off (no draft could be written)",
    "description_not_html": (
        "skipped, its description is not HTML (Course Studio writes HTML; another format is not "
        "read)"
    ),
    "table_missing": "skipped, its description has no marking table. " + TABLE_FIX,
    "table_invalid": "skipped, its marking table could not be read (B1.3)",
    "grade_scale_mismatch": (
        "skipped, its marking table's total is not the assignment's maximum grade"
    ),
    "not_submitted": "not submitted",
    "ready_for_release": "not graded, already ready for release in Moodle (not written)",
    "released": "not graded, already released in Moodle (not written)",
    "state_unknown": "not graded, its marking state is not one a draft can be written over",
}


# Stable, safe text for an unavailable draft criterion (UI-05). These strings never include
# learner excerpts, model output or evidence values.
DRAFT_REASON_TEXT: Final = {
    "criterion_set_invalid": "The draft criteria could not be matched safely. Grade this submission manually.",
    "criterion_set_mismatch": "The draft did not cover the assignment criteria exactly. Grade this submission manually.",
    "score_out_of_range": "A draft score was outside the criterion's allowed range. Grade this criterion manually.",
    "evidence_set_invalid": "The supplied evidence identifiers were ambiguous. Grade this criterion manually.",
    "evidence_not_found": "The draft referred to evidence that could not be verified. Grade this criterion manually.",
    "failed_check_full_score": "A required check failed, so the draft cannot award full marks. Review this criterion manually.",
}

# --- the job queue (design §6.3) ---------------------------------------------------------------

QUEUE_SETTING_RANGE: Final = (
    "{name} must be a whole number from {low} to {high}. Fix it in the environment, or remove it "
    "to use the default ({default})."
)

# --- the web service (design §6.1; PRD SEC-01, SEC-02, OPS-02 to OPS-04, UI-05) ---------------
# Every refusal is {code, message, hint}: what happened, then what to do next.

HEALTH_OK: Final = "ok"
HEALTH_DEGRADED: Final = "degraded"
ERRORS: Final[dict[str, tuple[str, str]]] = {
    "session_ended": (
        "Your session has ended or was not found.",
        "Open the grading assistant again from your Moodle course.",
    ),
    "session_wrong_tool": (
        "This session was started for another LearnOps tool.",
        "Open the grading assistant from its own link in your Moodle course.",
    ),
    "not_allowed": (
        "The grading assistant is for mentors and administrators only.",
        "If you mark this course, ask your Moodle administrator to check your role.",
    ),
    "gateway_not_set_up": (
        "The LTI gateway does not know the grading assistant yet.",
        "Ask the tool administrator to register the grading tool in the gateway.",
    ),
    "gateway_unavailable": (
        "The LTI gateway did not answer, so your session could not be checked.",
        "Try again in a minute. If it keeps failing, tell the tool administrator.",
    ),
    "gateway_bad_answer": (
        "The LTI gateway gave an answer the grading assistant cannot use.",
        "Tell the tool administrator; nothing was changed.",
    ),
    "gateway_not_configured": (
        "The grading assistant is not connected to the LTI gateway.",
        "The tool administrator sets GRADING_LTI_GATEWAY_URL.",
    ),
    # Course access (design §6.1, SEC-02) and the CSRF check (SEC-09).
    "course_not_found": (
        "This course was not found.",
        "Open the grading assistant from the Moodle course you want to work on.",
    ),
    "course_not_linked": (
        "This Moodle course is not linked to LearnOps yet.",
        "Ask the tool administrator to link the course, then open the grading assistant again.",
    ),
    "database_not_configured": (
        "The grading assistant is not connected to its database.",
        "The tool administrator sets GRADING_DATABASE_URL.",
    ),
    "database_unavailable": (
        "The grading database did not answer, so your course could not be checked.",
        "Try again in a minute. If it keeps failing, tell the tool administrator.",
    ),
    "not_from_the_page": (
        "This change did not come from the grading assistant's own page, so it was refused.",
        "Reload the grading assistant from your Moodle course and try again.",
    ),
    "csrf_not_configured": (
        "The grading assistant does not know its public address, so it cannot accept changes.",
        "The tool administrator sets GATEWAY_BASE_URL.",
    ),
    "job_not_found": (
        "This job was not found for the current course.",
        "Open the grading assistant from the course that started the job.",
    ),
    "job_not_cancellable": (
        "This job is no longer waiting, so it could not be cancelled.",
        "Only a queued job can be cancelled here. Refresh its status.",
    ),
}
CONFIG_BAD_PORT: Final = "{name} must be a port number from 1 to 65535. Set it, or remove it to use {default}."
CONFIG_BAD_SECONDS: Final = (
    "{name} must be a number of seconds above 0. Set it, or remove it to use {default}."
)
CONFIG_BAD_LOG_LEVEL: Final = "{name} must be DEBUG, INFO, WARNING or ERROR."
CONFIG_BAD_URL: Final = "{name} must be an http or https address with a host and no user name, query or fragment."
CONFIG_BAD_DATABASE_URL: Final = (
    "{name} must be a postgresql:// address. Its value is not shown, because it can hold a "
    "password."
)

# --- the worker command (design §6.2, §6.4) ----------------------------------------------------

WORKER_HELP: Final = (
    "Run a grading worker until it is stopped (SIGTERM or Ctrl+C). --dry-run lists the jobs it "
    "would claim; --check tests the settings, the database and Moodle for the queued jobs."
)
WORKER_BAD_USAGE: Final = (
    "Those options were not understood. Use: python -m grading.worker fetch|http_check "
    "[--dry-run | --check] [--config FILE]."
)
WORKER_NO_DATABASE: Final = (
    "A worker needs the grading database: set GRADING_DATABASE_URL to a postgresql:// address. "
    "Its value is never shown."
)
WORKER_DATABASE_DOWN: Final = (
    "The grading database did not answer ({kind}). Check GRADING_DATABASE_URL and that the "
    "database is running."
)
WORKER_DRY_RUN: Final = (
    "Dry run: {count} {kind} job(s) would be claimed; nothing was claimed."
)
WORKER_DRY_RUN_JOB: Final = (
    "  job {id}: course {course} on {site}, attempt {attempt} of {most}"
)
WORKER_CHECK_MOODLE: Final = "Course {course} on {site}: {error}"
WORKER_CHECK_NO_COURSE: Final = (
    "Course {course} on {site} was not found, or the service account cannot see it."
)
WORKER_CHECK_OK: Final = "OK: settings, database and Moodle answer for the {courses} course(s) with queued fetch jobs."
WORKER_CHECK_OK_HTTP: Final = (
    "OK: settings and database answer; {count} http_check job(s) are waiting. This worker never "
    "reaches Moodle; it tests demo links from the lab's tools host."
)

# --- the course check config (check_config.py, design 4.3(c), Q33) -------------------------------
# A message names the field and what is allowed, and never repeats a value from the file: the file
# is written by people and may hold a secret pasted by mistake.

CHECK_CONFIG_INVALID: Final = (
    "The course's check config cannot be used: {problems} Fix the file and run again; until then "
    "the command: checks of this course cannot run and need grading by hand."
)
CHECK_CONFIG_PROBLEM: Final = "{field}: {what}."
CHECK_CONFIG_TRUNCATED: Final = "Only the first {limit} problems are shown."
CHECK_CONFIG_FILE: Final = "file"
CHECK_CONFIG_FILE_TOO_LARGE: Final = (
    "it is larger than {limit} KiB; keep only the commands the course needs"
)
CHECK_CONFIG_NOT_YAML: Final = "it is not valid YAML (line {line})"
CHECK_CONFIG_NOT_YAML_NO_LINE: Final = "it is not valid YAML"
CHECK_CONFIG_DUPLICATE_KEY: Final = (
    "a name is written twice (line {line}); the second would silently replace the first"
)
CHECK_CONFIG_ANCHOR: Final = (
    "it uses a YAML anchor or alias (line {line}), which a check config does not allow; write the "
    "value out in full"
)
CHECK_CONFIG_TOO_MANY_BRACKETS: Final = (
    "it holds more than {limit} of the characters [ and {{, which a check config does not need; "
    "write a long list one entry per line"
)
CHECK_CONFIG_SEVERAL_DOCUMENTS: Final = "it holds more than one YAML document; keep one"
CHECK_CONFIG_ROOT: Final = (
    "it must be a mapping with the keys schema, image and commands"
)
CHECK_CONFIG_REQUIRED: Final = "is required"
CHECK_CONFIG_NOT_VALID: Final = "is not valid"
CHECK_CONFIG_HINTS: Final = {
    "schema": "must be exactly learnops.checks/v1",
    "image": (
        "must be the name of a check image (lower-case letters, digits, . _ -, starting with a letter "
        "or digit), never an image address"
    ),
    "commands": "must hold at least one command, each under its own name",
    "command name": (
        "a command name starts with a lower-case letter and has only lower-case letters, digits, "
        "- and _ (at most 64 characters)"
    ),
    "command": "must be a mapping with argv and timeout_s, and requires if the command needs a package",
    "argv": (
        "must be a list of 1 to 32 non-empty words with no NUL character, never one shell string"
    ),
    "timeout_s": "must be a whole number of seconds from 1 to 600",
    "requires": "must be a list whose entries are bin:<program> or python:<package>",
    "starter_hashes": (
        "must be a list of SHA-256 hashes of the raw bytes of a starter file, each 64 lower-case hexadecimal "
        "characters"
    ),
    "limits": "must be a mapping with cpus, memory_mb and total_timeout_s, each optional",
    "cpus": "must be 1 or 2 (the platform allows 2)",
    "memory_mb": "must be a whole number from 1 to 2048 (the platform allows 2048)",
    "total_timeout_s": "must be a whole number of seconds from 1 to 600 (the platform allows 600)",
}

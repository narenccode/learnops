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

PROGRAM_HELP: Final = "LearnOps grading assistant (Release 4): `fetch` reads a course, `write` queues approved grades."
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
ERR_USAGE: Final = (
    "{detail} Run `python -m grading <fetch|write> --help` for the options."
)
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
SIMILARITY_THRESHOLD_RANGE: Final = (
    "{name} must be a number above 0 and at most 1, with at most three decimals (for example 0.45). "
    "Fix it in the environment, or remove it to use the default ({default})."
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
    "bad_job_filter": (
        "The job list could not be filtered that way.",
        "Reload the status page; it asks for a known status and at most 200 jobs.",
    ),
    "job_not_found": (
        "This job was not found for the current course.",
        "Open the grading assistant from the course that started the job.",
    ),
    "job_not_cancellable": (
        "This job has already started or ended, so it could not be cancelled.",
        "Only a waiting job or a running check can be cancelled. Refresh its status.",
    ),
    "bad_page": (
        "That page number is not valid.",
        "Use a whole number from 1, or go back to the first page of submissions.",
    ),
    "redraft_not_allowed": (
        "This submission cannot be drafted again now.",
        "A new draft is possible only while it is drafted, in review or approved, before its marks "
        "are sent to Moodle. Reload the page to see its state.",
    ),
    "flag_not_found": (
        "This similarity flag was not found for the current course.",
        "Open the submission again from the course you launched the grading assistant from.",
    ),
    "flag_already_acknowledged": (
        "This similarity flag was already acknowledged.",
        "Nothing more is needed. Reload the submission to see who acknowledged it and when.",
    ),
    "submission_not_found": (
        "This submission was not found for the current course.",
        "Go back to the submission list of the course you opened the grading assistant from.",
    ),
    "bad_draft_set": (
        "The page did not say which draft it showed, so nothing was approved.",
        "Reload the submission and approve again.",
    ),
    "write_attempt_not_found": (
        "This write attempt was not found for the current course.",
        "Open the status page of the course you launched the grading assistant from.",
    ),
    "write_attempt_superseded": (
        "A newer write attempt exists for this submission, so this one was not sent again.",
        "Reload the status page and look at the newest attempt.",
    ),
    "write_not_retryable": (
        "This write cannot be sent again: it was written, Moodle already holds the intended values, "
        "or it differs from what was intended.",
        "Check this learner in Moodle's grading screen, and confirm or correct the grade there.",
    ),
    "write_approvals_changed": (
        "The approved marks changed after this write attempt, so it was not sent again.",
        "Send the grades again with Write grades; the new approvals are written as a new attempt.",
    ),
    "version_stale": (
        "The learner submitted again, so this version is out of date. Nothing was approved.",
        "Open the newest version from the submission list.",
    ),
    "not_reviewable": (
        "This grade is already queued for Moodle or written, so it can no longer be approved here.",
        "Check its write status in the submission list.",
    ),
    "no_usable_draft": (
        "This submission has no usable draft yet, so nothing was approved.",
        "Wait for the draft, or grade each criterion yourself.",
    ),
    "draft_changed": (
        "A newer draft was made after you opened this page. Nothing was approved.",
        "Reload the submission, check the new draft, and approve again.",
    ),
    "needs_review": (
        "Some criteria are flagged or have no draft, so they cannot be approved all at once.",
        "Review those criteria one by one.",
    ),
    "similarity_not_acknowledged": (
        "This submission has a similarity flag that no mentor has looked at yet, so it cannot be "
        "approved all at once.",
        "Open the submission, look at the similar submission and acknowledge the flag, then approve.",
    ),
    "already_decided": (
        "Someone has already decided on this submission. Nothing was approved twice.",
        "Reload the submission to see the decisions.",
    ),
    # Decisions per criterion (FR-G-05, FR-G-07; design §6.1, §9.6).
    "edit_conflict": (
        "Someone else changed this. Reload and review.",
        "Nothing you typed was saved. Reload the submission, check the latest decision, and decide again.",
    ),
    "criterion_not_found": (
        "This submission's marking table has no such criterion.",
        "Reload the submission from the list.",
    ),
    "bad_decision": (
        "The decision could not be read, so nothing was saved.",
        "Reload the submission and decide again.",
    ),
    "bad_score": (
        "The score must be a number from 0 to the criterion's points.",
        "Correct the score and save again.",
    ),
    "bad_feedback": (
        "The feedback must be text of at most 10000 characters.",
        "Shorten the feedback and save again.",
    ),
    "no_score": (
        "This criterion has no drafted score, so there is nothing to approve.",
        "Use Edit to give it a score and feedback.",
    ),
    "decision_unchanged": (
        "This criterion already has that decision. Nothing was saved.",
        "Reload the submission to see the current decision.",
    ),
    "nothing_to_revoke": (
        "This criterion has no approval to withdraw. Nothing was saved.",
        "Reload the submission to see the current decision.",
    ),
    "assignment_not_found": (
        "This assignment is not in the course's list, so nothing was confirmed.",
        "Fetch the course again to refresh the list, then confirm from the updated page.",
    ),
    "bad_idnumber": (
        "The B1 assignment id could not be read, so nothing was confirmed. It must be lower-case "
        "letters and digits separated by single hyphens, at most 100 characters.",
        "Choose the B1 assignment from the list and confirm again.",
    ),
    "assignment_already_confirmed": (
        "This assignment is already confirmed. A confirmation is made once, so nothing was changed.",
        "Reload the page to see the confirmed match. To correct it, ask an administrator to undo it.",
    ),
    "idnumber_already_confirmed": (
        "That B1 assignment is already confirmed for another assignment of this course. Nothing "
        "was changed.",
        "Choose a different B1 assignment, or ask an administrator to undo the other confirmation.",
    ),
}
CONFIG_BAD_PORT: Final = "{name} must be a port number from 1 to 65535. Set it, or remove it to use {default}."
CONFIG_BAD_SECONDS: Final = (
    "{name} must be a number of seconds above 0. Set it, or remove it to use {default}."
)
CONFIG_BAD_LOG_LEVEL: Final = "{name} must be DEBUG, INFO, WARNING or ERROR."
CONFIG_BAD_URL: Final = "{name} must be an http or https address with a host and no user name, query or fragment."
CONFIG_NO_PAGES: Final = (
    "{name} names a folder without the built pages (no index.html in it). Build them with "
    "`npm run build` in modules/grading/frontend and set {name} to its dist folder, or leave it empty."
)
CONFIG_BAD_PREFIX: Final = (
    "{name} must be a path that starts with / and does not end with one, for example /grading, "
    "with no . or .. part, or be empty."
)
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
    "Those options were not understood. Use: python -m grading.worker fetch|http_check|draft "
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
WORKER_CHECK_OK: Final = "OK: settings, database and Moodle answer for the {courses} course(s) with queued {kind} jobs."
WORKER_CHECK_NO_SPEND: Final = (
    "The database account cannot read the hosted AI spend: it needs EXECUTE on both "
    "shared.hosted_spend_usd() and shared.hosted_unreconciled_attempts(), so every hosted call would "
    "be refused. Ask the database owner to apply shared migration 0004 and "
    "modules/grading/db/grading_app_role.sql, then run the check again."
)
WORKER_CHECK_NO_MODEL_LOG: Final = (
    "The database account cannot add to the model call log (INSERT on shared.model_calls), so "
    "no draft could be recorded. Ask the database owner to apply "
    "modules/grading/db/grading_app_role.sql, then run the check again."
)
WORKER_CHECK_OK_DRAFT: Final = (
    "OK: settings, database and the model call log answer; {count} draft job(s) are waiting. "
    "MODEL_PROVIDER is {provider}. No model was called."
)
WORKER_CHECK_OK_SIMILARITY: Final = (
    "OK: settings and database answer; {count} similarity job(s) are waiting. Method {method}; "
    "a cohort above {most} version(s) is not checked (GRADING_SIMILARITY_MAX_COHORT). This worker "
    "never reaches Moodle or a model."
)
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
CHECK_CONFIG_NOT_UTF8: Final = "it contains a character that cannot be written as UTF-8; read the file as UTF-8 and try again"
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

# --- the retention command (PRD C3.5 "What is kept"; design §9.4) --------------------------------

RETENTION_HELP: Final = (
    "Delete report excerpts, check results, similarity fingerprints and similarity flags older than "
    "GRADING_RETENTION_DAYS, and empty the "
    "payload (demo link, repository URL) of jobs that ended before then. --dry-run counts what is "
    "due and changes nothing; --check tests the settings and the database."
)
RETENTION_BAD_USAGE: Final = (
    "Those options were not understood. Use: python -m grading.retention [--dry-run | --check] "
    "[--config FILE]."
)
RETENTION_NO_DATABASE: Final = (
    "The retention command needs the grading database: set GRADING_DATABASE_URL to a postgresql:// "
    "address. Its value is never shown."
)
RETENTION_CHECK_OK: Final = "OK: settings and database answer. Rows are kept for {days} day(s) (GRADING_RETENTION_DAYS)."
RETENTION_DRY_RUN: Final = (
    "Dry run: {excerpts} report excerpt(s), {checks} check result(s), {fingerprints} similarity "
    "fingerprint(s) and {flags} similarity flag(s) are due, and {jobs} "
    "ended job(s) still hold a payload (kept {days} day(s); cutoff {cutoff}). Nothing was changed; "
    "run without --dry-run to delete them and empty the payloads."
)
RETENTION_DONE: Final = (
    "Deleted {excerpts} report excerpt(s), {checks} check result(s), {fingerprints} similarity "
    "fingerprint(s) and {flags} similarity flag(s), and emptied the payload of "
    "{jobs} ended job(s) (kept {days} day(s); cutoff {cutoff}). Each change is in the audit log. "
    "Deleted rows and payloads come back only from a backup."
)
WRITE_SEND_STOPPED: Final = (
    "The grade was not sent: the worker lost its job, or the write waited too long after it was "
    "recorded. Nothing reached Moodle. The same approval is never written twice, so to write it, "
    "approve a criterion again in the review (a new approval is a new write); a retry of the "
    "attempt itself (design 6.1) is not built yet."
)
WRITE_HELP: Final = (
    "Queue the approved grades of a course for the write worker (python -m grading.worker write), "
    "which writes them to Moodle as readyforrelease, never released. Needs --approved-only. "
    "--dry-run lists every version with what it would write; --check lists the versions a "
    "precondition refuses (exit 1 if any)."
)
HELP_APPROVED_ONLY: Final = "Required: only versions whose every criterion a mentor approved or edited are written."
HELP_WRITE_DRY_RUN: Final = "List every version with its result and the grade it would write; nothing is queued or sent."
HELP_WRITE_CHECK: Final = "List the versions a precondition refuses: exit 0 if none, 1 if any. Nothing is queued or sent."
WRITE_NEEDS_APPROVED_ONLY: Final = (
    "grading write needs --approved-only: it only ever writes grades a mentor approved. Nothing "
    "was read, queued or sent."
)
WRITE_NO_DATABASE: Final = (
    "grading write needs the grading database, where the approvals are: set GRADING_DATABASE_URL. "
    "Nothing was queued or sent."
)
WRITE_DATABASE_DOWN: Final = (
    "The grading database did not answer ({kind}), so nothing was queued or sent. Try again, or "
    "check GRADING_DATABASE_URL."
)
WRITE_PLAN_HEADER: Final = (
    "Write plan for course {course_id} on {site}: {ready} ready, {waiting} waiting for review, "
    "{refused} refused, {done} already queued or written. Nothing is queued or sent (dry run)."
)
WRITE_PLAN_READY: Final = (
    "  version {version} (learner {learner}): ready: {grade} / {points}, state readyforrelease, "
    "feedback {comment} characters as the mentor saw it; before: grade {before_grade}, "
    "state {before_state}"
)
WRITE_PLAN_WAITING: Final = (
    "  version {version} (learner {learner}): waiting for review ({code})"
)
WRITE_PLAN_REFUSED: Final = "  version {version} (learner {learner}): refused: {code}"
WRITE_PLAN_DONE: Final = (
    "  version {version} (learner {learner}): already queued or written: job {job} ({status})"
    "{attempt}"
)
WRITE_PLAN_ATTEMPT: Final = "; attempt {status}"
WRITE_PLAN_ATTEMPT_CODE: Final = "; attempt {status} ({code})"
WRITE_CHECK_OK: Final = "OK: no approved version is refused; {ready} ready to write."
WRITE_CHECK_PROBLEMS: Final = (
    "{refused} approved version(s) would be refused (codes above); {ready} ready. Fix them in "
    "Moodle or in the review, or fetch again for a changed submission."
)
WRITE_QUEUED_JOB: Final = "Queued write job {id}."
WRITE_QUEUED: Final = (
    "Queued {queued} write job(s) for course {course_id} on {site}; {refused} refused, {waiting} "
    "waiting for review, {done} already queued or written (run --dry-run to see each). Start the "
    "worker to send them: python -m grading.worker write. Undo: before it runs, cancel a queued job "
    "(module README); after a write, the mentor changes the grade in Moodle while it is unreleased."
)

# --- the smoke test (`python -m grading.smoke`; FR-C-08, design row 27, T42) ---------------------
# Messages for people go to stderr. The JSON `detail` texts are fixed phrases: the harness keeps them,
# so they never hold an address, a token, a path or the text of an error.
SMOKE_NO_SETTING: Final = (
    "{name} is not set. Set it in the environment and run the test again."
)
SMOKE_BAD_URL: Final = (
    "{name} must be an https address such as https://tools.example, or with the path a proxy serves "
    "Grading under, such as https://tools.example/grading (http is accepted only for localhost, "
    "127.0.0.1 or [::1]), because the session is sent with every request. Fix it and run the test "
    "again."
)
SMOKE_BAD_NUMBER: Final = "{name} must be a whole number of seconds from 1 to 86400. Fix it or remove it to use {default}."
SMOKE_BAD_COURSE: Final = (
    "{name} must be the Moodle course id (a whole number) of the course the harness restored. Fix "
    "it and run the test again."
)
SMOKE_BAD_FLAG: Final = (
    "{name} must be true or false. Fix it or remove it to use false."
)
SMOKE_BAD_ARGUMENTS: Final = (
    "The smoke test takes only --check and --dry-run (the text you gave is not repeated because it "
    "can hold a secret). Settings and the session come from GRADING_SMOKE_ variables, never the "
    "command line."
)
SMOKE_CHECKED: Final = (
    "The settings are complete. No step was run and nothing was queued."
)
SMOKE_PLAN: Final = (
    "Would check /health and the session, open the course, queue one fetch and wait for it, read "
    "the review list{drafts}. Nothing is ever written to Moodle. Nothing was queued."
)
SMOKE_PLAN_DRAFTS: Final = ", and wait for a draft"
SMOKE_OK: Final = "ok"
SMOKE_NOT_RUN_SETTINGS: Final = "settings are missing or wrong"
SMOKE_NOT_RUN_CHECK: Final = "no step is run by --check or --dry-run"
SMOKE_NOT_RUN_REFUSED: Final = (
    "the service refused the session or the course is not set up"
)
SMOKE_NOT_RUN_BEFORE: Final = "an earlier step failed"
SMOKE_NOT_RUN_NOTHING_STORED: Final = "nothing was stored: no assignment of the course is confirmed for Grading, or none was submitted"
SMOKE_NOT_RUN_DRAFTS_OFF: Final = "needs the model: set GRADING_SMOKE_DRAFTS=true"
SMOKE_NOT_RUN_NO_SUBMISSION: Final = "no stored submission to draft"
SMOKE_NOT_RUN_WRITE: Final = (
    "the smoke test never writes to Moodle (a mentor approves every grade)"
)
SMOKE_HEALTH_FAILED: Final = "the service did not answer /health with its database ok"
SMOKE_SESSION_FAILED: Final = "the session could not be checked"
SMOKE_COURSE_FAILED: Final = "the course could not be opened"
SMOKE_FETCH_QUEUE_FAILED: Final = "the fetch could not be queued"
SMOKE_FETCH_POLL_FAILED: Final = "the fetch job status could not be checked"
SMOKE_FETCH_ENDED: Final = "the fetch job ended as {status}"
SMOKE_FETCH_ENDED_CODE: Final = "the fetch job ended as {status} ({code})"
SMOKE_STORED: Final = "{total} submission version(s) stored"
SMOKE_LIST_FAILED: Final = "the review list could not be read"
SMOKE_DRAFT_UNAVAILABLE: Final = "the model gave no usable draft"
SMOKE_DRAFT_CHECK_FAILED: Final = "the draft status could not be checked"
SMOKE_TIMEOUT: Final = "did not finish within the time limit"
SMOKE_STEP_FAILED: Final = "the step failed"

# The model comparison study, `python -m grading.bench` (FR-M-03; design §11.2, §11.4, §12.5).
BENCH_NOT_RUN_SCOPE: Final = (
    "not run: the Release 4 report covers grading drafts only (design §12.5, option A, "
    "proposed; waiting for the guide)"
)
BENCH_NOT_RUN_STRETCH: Final = (
    "not run: practice drafts are stretch work (FR-S-12, Release 5)"
)
BENCH_SET_FILE: Final = "Could not read {path} ({error}). Check that the B8.6 and B8.4 test sets are complete."
BENCH_SET_SHAPE: Final = "{path} does not match its marking table or the set's form. Fix the test data, then run again."
BENCH_CHECK_EVIDENCE: Final = (
    "{result} (the B8.4 author's expected outcome; the check itself was not run)"
)
BENCH_NOTE_REFERENCE: Final = (
    "Reference grades: {mentor}, a student acting as mentor (a recorded deviation from PRD B8.4 "
    "and G-5)."
)
BENCH_NOTE_CHECKS: Final = (
    "Check results are the B8.4 author's expected outcomes, the same for every provider: no check "
    "and no learner code was run (the sandbox, FR-G-02, is not built)."
)
BENCH_NOTE_REVIEW_TIME: Final = "Mentor review time: not measured. It needs the timed review session of design §11.2 (Q46)."
BENCH_NOTE_WRONG: Final = (
    "Wrong-answer rate: only its score part is computed (Q48). Whether evidence and feedback are "
    "supported needs a blinded mentor's review."
)
BENCH_NOTE_SPEND_CAP: Final = "Spend cap: model_interface has none yet (PRD A15.5). Agree a budget before a hosted run."
BENCH_PROVISIONAL_BANNER: Final = (
    "PROVISIONAL: the B8.6 set or its rubric is not fixed (rubric.yaml frozen: false). These "
    "numbers are not the comparison report."
)
BENCH_PLAN: Final = (
    "Would draft {calls} of {items} B8.6 grading items with provider {provider} (about {tokens} "
    "input tokens, before the prompt) and write report.json and report.md to {out}. Nothing was called."
)
BENCH_PLAN_NOT_RUN: Final = "{task}: {why}"
BENCH_CHECK_SET: Final = "set: ok, {items} grading items built from the test data"
BENCH_CHECK_PROVIDER_OK: Final = "provider: ok, {name}"
BENCH_CHECK_PROVIDER_FAIL: Final = "provider: not available. {error}"
BENCH_CHECK_DATABASE_OK: Final = "database: ok"
BENCH_CHECK_RUBRIC: Final = "rubric: {state}"
BENCH_NO_DATABASE: Final = (
    "database: GRADING_DATABASE_URL is not set. Every model call is logged to shared.model_calls; "
    "set it, then run again."
)
BENCH_DATABASE_DOWN: Final = "database: did not answer ({kind}). Check that it is running and reachable. Nothing was called."
BENCH_PROVIDER_MISMATCH: Final = (
    "--provider is {flag} but MODEL_PROVIDER is {env}. Set MODEL_PROVIDER={flag} for this run. "
    "Nothing was called."
)
BENCH_OUT_NOT_EMPTY: Final = (
    "{path} already exists. Name a new folder or file; nothing is overwritten."
)
BENCH_OUT_RESULTS_NOT_FROZEN: Final = (
    "The rubric is not frozen, so nothing may go into the set's results folder. Name a folder "
    "outside testdata/b8-6-model-comparison/results."
)
BENCH_DONE: Final = (
    "Drafted {drafted} of {items} items ({failures} transport failures). Report: {out}. "
    "Undo: delete that folder."
)
BENCH_REPORT_UNREADABLE: Final = (
    "{path} is not a model-bench report ({error}). Give the report.json of a run."
)
BENCH_COMPARE_PROMPTS: Final = (
    "The runs used different prompt versions ({versions}). A comparison needs the same prompts for "
    "every provider (module rule 7): run them again with one version."
)
BENCH_COMPARE_OK: Final = "{count} reports can be compared."

# The worker containers' health check (`python -m grading.worker_health <kind>`; PRD OPS-03).
WORKER_HEALTH_USAGE: Final = "unhealthy: give one worker kind ({kinds}). Fix the health check command in compose.yaml."
WORKER_HEALTH_NO_DATABASE: Final = "unhealthy: GRADING_DATABASE_URL is not set. Set it in .env, then restart the container."
WORKER_HEALTH_DATABASE_DOWN: Final = "unhealthy: the database did not answer ({error_type}). Check that it is running and reachable."
WORKER_HEALTH_STALE: Final = (
    "unhealthy: no {kind} heartbeat from this container in {seconds} s. "
    "See `docker compose logs` for this worker."
)
WORKER_HEALTH_OK: Final = "ok: {kind} heartbeat within {seconds} s"

# The timed grading study, `python -m grading.timing` (PRD G-4, acceptance A2; design §11.2, Q46).
TIMING_SHEET_UNREADABLE: Final = "The recording sheet {path} could not be read ({error}). Check the path and try again."
TIMING_SHEET_TOO_BIG: Final = "The recording sheet {path} is larger than {limit} bytes. Give the CSV of one study, not another file."
TIMING_SHEET_NOT_TEXT: Final = (
    "The recording sheet {path} is not UTF-8 text. Save it as a CSV and try again."
)
TIMING_SHEET_COLUMNS: Final = "The recording sheet lacks the column(s): {missing}. Use the header in the protocol (docs/grading-timing-protocol.md)."
TIMING_SHEET_EMPTY: Final = "The recording sheet {path} has a header and no rows. Add one row per grading attempt."
TIMING_SHEET_OLD_LAYOUT: Final = (
    "This is the older nine-column sheet. The tool now reads recording sheet v2 (one row per attempt, 13 columns): "
    "add attempt, status, reason and authorised_by. See section 4 of docs/grading-timing-protocol.md."
)
TIMING_UNKNOWN_COLUMNS: Final = "The sheet has unknown column(s): {names}. They are ignored; remove them so nothing private is kept in the sheet."
TIMING_ROW_PROBLEM: Final = "Line {line}: {why} The row is left out."
TIMING_WHY_EMPTY_LABEL: Final = "mentor and submission must not be empty."
TIMING_WHY_MODE: Final = "mode must be `manual` or `assisted`."
TIMING_WHY_LABEL: Final = "{field} must be a label such as mentor-01 or peer-01 (lower-case letters, digits and -, at most 32), never a name."
TIMING_WHY_SUBMISSION: Final = (
    "submission must be a B8.4 id such as s001, never text from a submission."
)
TIMING_WHY_SESSION: Final = "session must be 1 or 2."
TIMING_WHY_ATTEMPT: Final = "attempt must be a whole number from 1."
TIMING_WHY_STATUS: Final = "status must be `valid` or `invalid`."
TIMING_WHY_VALID_HAS_REASON: Final = (
    "a valid attempt has no reason and no authorised_by; leave both empty."
)
TIMING_WHY_REASON: Final = "an invalid attempt needs a reason: {reasons}."
TIMING_WHY_AUTHORISER: Final = (
    "an invalid attempt needs authorised_by, the label of who decided."
)
TIMING_WHY_SELF_AUTHORISED: Final = (
    "authorised_by must not be the mentor of that attempt."
)
TIMING_WHY_TIME: Final = (
    "start and end must be ISO 8601 times such as 2026-12-28T10:05:00."
)
TIMING_WHY_ZONE: Final = "start and end must both have a time zone, or both have none."
TIMING_WHY_ORDER: Final = "end must be after start."
TIMING_WHY_IDLE_NUMBER: Final = (
    "idle_gaps must be a whole number and idle_seconds a number, both 0 or more."
)
TIMING_WHY_IDLE_SHORT: Final = "{gaps} idle gap(s) must add up to at least {seconds} s each (a gap under 3 minutes is working time)."
TIMING_WHY_IDLE_ALL: Final = (
    "idle_seconds is not less than the whole time, so nothing was worked."
)
TIMING_WHY_MACHINE: Final = "machine_seconds must be a number of 0 or more, or empty."
TIMING_DUPLICATE: Final = "Line {line}: {submission} ({mode}) attempt {attempt} was already recorded on line {first}. The later row is left out."
TIMING_UNPAIRED: Final = "{submission} has no valid {mode} attempt. It is left out: the pass rule is on the same submissions."
TIMING_TWO_VALID: Final = "{submission} has more than one valid {mode} attempt. It is left out: a rerun replaces an invalid attempt only; mark the one that does not count invalid, with its reason."
TIMING_MIXED_ZONES: Final = "{submission} has times with a time zone and times without. It is left out: the order cannot be told."
TIMING_SAME_START: Final = "{submission} has the same start time in both modes. It is left out: the order cannot be told."
TIMING_NOT_IN_PLAN: Final = (
    "{submission} is not in the plan. It is left out: its assigned order is not known."
)
TIMING_BAD_ROWS: Final = "No figures are printed while a row or plan line is wrong, because a dropped row would change them. Fix the lines above (`--check` lists them) and run again."
TIMING_NO_PAIRS: Final = "No submission has both a valid manual and a valid assisted attempt, so there is nothing to compare. Add the missing rows."
TIMING_CHECK_OK: Final = "ok: {rows} rows, {pairs} submissions with both times."
TIMING_OUT_EXISTS: Final = "{path} already exists and is not overwritten. Choose a new --out file or delete the old one."
TIMING_WROTE: Final = "Wrote {path}."
TIMING_DRY_RUN: Final = "Dry run: nothing was written."
TIMING_TITLE: Final = "# Grading time study (G-4, A2), PROVISIONAL"
TIMING_LAYOUT: Final = (
    "Sheet layout: recording sheet v2 (one row per attempt, 13 columns)."
)
TIMING_SUMMARY: Final = (
    "{pairs} submissions with a manual and an assisted time. Median manual {manual} min, "
    "median assisted {assisted} min, a reduction of {reduction} (target: at least {target})."
)
TIMING_MET: Final = "By the pass rule the median assisted time is at least {target} below the median manual time."
TIMING_NOT_MET: Final = "By the pass rule the median assisted time is **not** at least {target} below the median manual time."
TIMING_INTERVAL: Final = "95 % interval of the reduction (resampling the submissions): {low} to {high}. It is wide when there are few submissions."
TIMING_INTERVAL_BELOW_TARGET: Final = (
    "The interval reaches below the target, so the result is not firm."
)
TIMING_NO_INTERVAL: Final = "No interval: it needs at least two submissions."
TIMING_BALANCED: Final = (
    "Counterbalanced ({kind} order): {m} submissions manual first, {a} assisted first."
)
TIMING_NOT_BALANCED: Final = "**Not counterbalanced** ({kind} order): {m} submissions manual first, {a} assisted first. The protocol asks for half each; the order can favour one mode."
TIMING_BY_ORDER: Final = "Reduction by actual order (a check), {order}: {reduction} over {count} submissions."
TIMING_BY_ASSIGNED: Final = "Reduction by assigned order (the main result), {order}: {reduction} over {count} submissions."
TIMING_GAP: Final = "Gap between the assigned orders: {points} percentage points (manual first minus assisted first). Read the pooled figure with this gap in view."
TIMING_NO_PLAN: Final = "No plan was given (--plan), so the assigned order is not known; only the actual order is shown."
TIMING_DIFFERING: Final = "Assigned and actual order differ for: {names}."
TIMING_SAME_ORDER: Final = (
    "Assigned and actual order are the same for every submission."
)
TIMING_EXPOSURE: Final = "{count} submission(s) had an earlier invalid attempt before their last valid one (an exposure the plan did not count on). {without}"
TIMING_EXPOSURE_WITHOUT: Final = (
    "Reduction without them: {reduction} over {pairs} submissions."
)
TIMING_EXPOSURE_NONE_LEFT: Final = (
    "Every submission had one, so there is nothing to compare without them."
)
TIMING_NO_EXPOSURE: Final = "No submission had an earlier invalid attempt."
TIMING_RERUNS: Final = "{count} submission(s) include a rerun. {without}"
TIMING_RERUN_WITHOUT: Final = (
    "Reduction without them: {reduction} over {pairs} submissions."
)
TIMING_RERUN_NONE_LEFT: Final = (
    "Every submission had one, so there is nothing to compare without them."
)
TIMING_MENTORS: Final = (
    "The same mentor did both modes for {same} submission(s); a different mentor for {different}. A different mentor "
    "adds a difference of speed between people that this design cannot separate from the effect of the assistant."
)
TIMING_INVALID_HEADER: Final = (
    "Invalid attempts (kept in the record, not in the figures):"
)
TIMING_INVALID_ROW: Final = (
    "- {submission} {mode} attempt {attempt}: {reason}, authorised by {authorised_by}"
)
# The plan file of the study: one line per submission, the mode to do first.
TIMING_PLAN_COLUMNS: Final = (
    "The plan lacks the column(s): {missing}. Use the header `submission,first`."
)
TIMING_PLAN_EMPTY: Final = "The plan {path} has a header and no rows."
TIMING_PLAN_PROBLEM: Final = "Plan line {line}: {why} The line is left out."
TIMING_PLAN_WHY_EMPTY: Final = "submission must not be empty."
TIMING_PLAN_WHY_ID: Final = "submission must be a B8.4 id such as s001."
TIMING_PLAN_WHY_FIRST: Final = "first must be `manual` or `assisted`."
TIMING_PLAN_WHY_DUPLICATE: Final = (
    "{submission} is already in the plan on line {first}."
)
TIMING_IDLE: Final = (
    "Idle gaps over 3 minutes left out: {gaps} gap(s), {minutes} min in total."
)
TIMING_MACHINE: Final = "Machine time (reported separately, not counted): median {minutes} min over {count} assisted submissions."
TIMING_LEFT_OUT: Final = "Left out or ignored:"
TIMING_PROVISIONAL: Final = "Definitions are provisional until the design is approved (Q46). This report holds numbers and ids only."

# The similarity calibration, `python -m grading.similarity.calibrate` (design §3.1; testdata/b8-7-code-similarity).
CALIBRATE_NO_INDEX: Final = "The folder {path} has no readable index.json. Make the pairs first with testdata/b8-7-code-similarity/make_pairs.py."
CALIBRATE_BAD_INDEX: Final = "The index.json in {path} is not what make_pairs.py writes ({why}). Make the pairs again."
CALIBRATE_MISSING_FOLDER: Final = (
    "The pair folder {folder} named in index.json is missing. Make the pairs again."
)
CALIBRATE_BAD_K: Final = (
    "--k must be a list of whole numbers from 3 to 50, such as 5,7,9."
)
CALIBRATE_TEST_NEEDS_THRESHOLD: Final = "The test split is used once, with thresholds already frozen. Give --threshold-code (the value to test) and run again."
CALIBRATE_TEST_USED: Final = "The test split was already used (see {marker}). It is used once; the guide decides whether to run it again."
CALIBRATE_DEV_REFUSES_THRESHOLD: Final = "--threshold-code is for the test split. The development split finds the threshold itself."
CALIBRATE_TEST_ONE_METHOD: Final = (
    "The test split uses one method: give one --k value, not a list."
)

# The evidence of a sandbox check result (design §9.2.2 step 5): fixed wording, with only the check's own
# argument from the marking table. Never text from the repository or from a helper's answer.
CHECK_OUTPUT_TRUNCATED: Final = (
    "[output_truncated] Output was cut; only the last part is shown. "
)
CHECK_FILE_FOUND: Final = "The file {path} is in the repository."
CHECK_FILE_MISSING: Final = "The file {path} is not in the repository."
CHECK_SECTIONS_FOUND: Final = "Every listed section is in the README."
CHECK_SECTIONS_MISSING: Final = "The README lacks the section(s): {missing}."
CHECK_PATH_NOT_ALLOWED: Final = (
    "The path {path} leaves the repository or is not allowed, so it was not read."
)
CHECK_README_UNREADABLE: Final = "The README could not be read (it is not UTF-8 text, is too large, or links outside the repository)."
CHECK_WORDS_ENOUGH: Final = "The report has at least {minimum} words."
CHECK_WORDS_FEW: Final = "The report has fewer than {minimum} words."
CHECK_REPORT_UNAVAILABLE: Final = (
    "The report could not be read, so its words were not counted."
)
CHECK_BAD_ARGUMENT: Final = (
    "The check's argument is not a whole number of 1 or more, so it was not run."
)
CHECK_HELPER_FAILED: Final = (
    "The check could not run: the fixed helper did not answer in the expected form."
)
CHECK_UNKNOWN: Final = "The check {name} is not one this step knows, so it was not run."

# Checks that are stored without being run (the `check` job's plan; design §4.3(c), §5.3).
CHECK_NO_REPO_EVIDENCE: Final = "No usable repository link was found in the submission ({reason}), so this check was not run."
CHECK_URL_NOT_ALLOWED: Final = "The repository link is not a plain https link, so it was not cloned and this check was not run."
CHECK_COURSE_CHECKS_MISSING: Final = (
    "This course has no usable check configuration, so this check was not run. "
    "Ask the operator to add or fix the course's check file."
)
CHECK_CONFIG_NOT_A_FILE: Final = (
    "it is not a plain file (a link or a folder is not read); put the file itself there"
)
CHECK_CONFIG_UNREADABLE: Final = (
    "the file cannot be read; check that the user running Grading may read it"
)
CHECK_COMMAND_NOT_CONFIGURED: Final = (
    "The command {name} is not in this course's check configuration, so it was not run."
)

# -- python -m grading.sandbox --

SANDBOX_HELP = (
    "Remove what finished or dead sandbox jobs left behind, or check the sandbox host."
)
SANDBOX_BOTH_MODES = "Use --dry-run or --check, not both."
SANDBOX_BAD_SETTING = (
    "{name} is missing or wrong. Set it as in .env.example and run again."
)
SANDBOX_NO_DOCKER = (
    "Docker cannot be reached. Start it, or run this on the sandbox host."
)
SANDBOX_ALREADY_RUNNING = "Another sandbox worker is running on this host. Stop it first, or let it do the work."
SANDBOX_NOT_CLEAN = (
    "Something left from before could not be removed, so no job was taken. Run "
    "`python -m grading.sandbox` to see it, remove it and start again."
)
SANDBOX_NO_RULES = (
    "The firewall rules could not be read. Pass the output of `sudo iptables -S`."
)
SANDBOX_STILL_NOT_CHECKED = (
    "not checked: that DNS queries are dropped on the host and that the reaper is running. "
    "Check these on the sandbox host."
)
SANDBOX_WOULD_REMOVE = "would remove {kind} {name}"
SANDBOX_REMOVED = "removed {kind} {name}"
SANDBOX_NOT_REMOVED = "could not remove {kind} {name}: run again, or remove it by hand"
SANDBOX_WOULD_RUN = (
    "would take check jobs and run them with check images [{images}] and {hosts} clone host(s). "
    "Nothing is claimed in a dry run."
)
SANDBOX_NOTHING = "Nothing to remove."
SANDBOX_FOLDERS_NOT_CHECKED = (
    "work folders not checked: set GRADING_SANDBOX_VOLUME_HELPER and run again"
)
SANDBOX_PRUNE_FAILED = (
    "could not remove every old work folder: run again, or check the volume helper"
)
SANDBOX_PASS = "pass  {what}"
SANDBOX_FAIL = "FAIL  {what}"
SANDBOX_NOT_CHECKED = (
    "not checked: DNS queries dropped on the host, firewall rules, that the approved "
    "addresses match them, outbound DNS rules and whether the reaper is running. "
    "Check these on the sandbox host."
)

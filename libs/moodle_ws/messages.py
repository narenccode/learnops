"""User-facing messages of the Moodle client (PRD UI-05: what happened, then what to do next).

No message here may contain a token, a full URL or request parameters (PRD SEC-03, OPS-04): only
names LearnOps itself defines, such as setting names and file names. A value a caller supplied is
never repeated: a token made of letters and digits cannot be told apart from a plain name, so no
filter could make that safe.
"""

from __future__ import annotations

from typing import Final

FUNCTION_NOT_ALLOWED: Final = (
    "That function is not in the B4 allow-list, so it was not sent to Moodle. Use a "
    "listed function, or add this one to B4 through /contract-change."
)
WORKFLOW_STATE_REQUIRED: Final = (
    "{function} must send the workflow state '{state}', so nothing was sent to Moodle. Set "
    "workflowstate to '{state}'."
)
RELEASE_REFUSED: Final = (
    "{function} tried to send the state '{state}', so nothing was sent to Moodle. LearnOps never "
    "releases grades; a mentor releases them in Moodle."
)
WRITE_NEEDS_HELPER: Final = (
    "A grade write is sent only through write_draft_grade(), which checks the maximum grade, the "
    "learner's state and marking workflow and reads the result back, so nothing was sent to "
    "Moodle. Call write_draft_grade() instead."
)
ATTEMPT_REQUIRED: Final = (
    "mod_assign_save_grade needs the explicit attempt being graded (a whole number from 0, never "
    "-1), so nothing was sent to Moodle. Pass the attempt number you graded."
)
PINNED_ZERO_REQUIRED: Final = (
    "mod_assign_save_grade must send applytoall=0 and addattempt=0 (B4 R15), so nothing was sent "
    "to Moodle. Set both to 0."
)
GRADE_NOT_A_NUMBER: Final = (
    "The grade is not a plain number of 0 or more, so nothing was sent to Moodle. Pass the "
    "approved grade as a number, for example 84.5."
)
OUTCOME_VERIFIED: Final = (
    "The draft grade was written and read back, and it matches what was sent. A mentor releases it "
    "in Moodle."
)
OUTCOME_NOT_VERIFIED: Final = (
    "The draft grade could not be confirmed by reading it back, so it is not counted as written. "
    "It was not sent again. Check it in Moodle and decide what to do next."
)
OUTCOME_UNCERTAIN: Final = (
    "Moodle did not confirm the write, and the read-back did not show it either. It was not sent "
    "again. Check the grade in Moodle and decide what to do next."
)
OUTCOME_REFUSED_LOCKED: Final = (
    "The learner's grade is already ready for release or released, so nothing was sent. Change it "
    "in Moodle if it must change."
)
OUTCOME_REFUSED_OUT_OF_RANGE: Final = (
    "The grade is below 0 or above the assignment's maximum, so nothing was sent. Correct the "
    "grade and approve it again."
)
OUTCOME_REFUSED_STATE_UNKNOWN: Final = (
    "The learner's current grading state or latest attempt could not be confirmed, so nothing was "
    "sent: LearnOps cannot show the grade is not locked, or the draft is not for the latest "
    "attempt. Check the learner in Moodle."
)
OUTCOME_REFUSED_WORKFLOW_OFF: Final = (
    "Marking workflow is off for this assignment, so nothing was sent: the grade could be shown "
    "to the learner at once. Turn marking workflow on in Moodle first."
)
OUTCOME_REFUSED_ALREADY_GRADED: Final = "This learner already has a grade in Moodle, so LearnOps did not write. Check it in Moodle."
OUTCOME_REFUSED_COMMENTS_OFF: Final = (
    "This assignment does not accept feedback comments, so nothing was sent. Turn them on in "
    "Moodle, or grade it there."
)
OUTCOME_REFUSED_GROUP_MODE: Final = (
    "This course or assignment uses separate groups, which LearnOps cannot read yet, so nothing "
    "was sent. Grade it in Moodle."
)
FLAT_PARAMETER_NAMES: Final = (
    "A grade write takes plugindata as a mapping, and no parameter name with [ or ], so nothing "
    "was sent to Moodle. Pass the feedback inside a plugindata mapping."
)
WRITE_CONTEXT_REQUIRED: Final = (
    "A grade write needs the write context of its own assignment, from read_write_context(), so "
    "nothing was sent to Moodle. Read it for this assignment and pass it."
)
OUTCOME_NEEDS_MENTOR_CONFIRMATION: Final = (
    "Moodle did not confirm the write, but reading it back shows the grade that was sent. It was "
    "not sent again. Check it in Moodle and confirm it before it counts as written."
)
OUTCOME_ACCESS_DENIED: Final = (
    "The service account cannot see or grade this learner's submission, so nothing was written. "
    "Ask your administrator."
)
OUTCOME_NO_SUBMISSION: Final = "The learner has no submission, so nothing was written. Grade them in Moodle if needed."
OUTCOME_NO_GRADE: Final = "The submission has no approved grade, so nothing was written. Approve a grade first."
OUTCOME_SKIPPED_SUSPENDED: Final = "The learner is suspended in this course, so they were skipped. Grade them in Moodle if needed."
MISSING_SETTING: Final = (
    "{variable} is not set. Set it in the environment before contacting Moodle."
)
PLACEHOLDER_SETTING: Final = "{variable} still has the placeholder from .env.example. Set the real value in the environment."
UNKNOWN_SITE: Final = "That is not a Moodle site. Use one of: {allowed}."
PLAIN_HTTP_REFUSED: Final = (
    "The address of Moodle site '{site}' uses plain http, so the token would travel unencrypted. "
    "Use an https address. A lab site that has only http can set {variable}=true; "
    "that setting is for the lab only, never for a real site."
)
SAME_TOKEN_ON_BOTH_SITES: Final = (
    "{variable} hold the same token. Each Moodle site has its own service account "
    "and token (PRD B4); set a different token for each site."
)
ALLOW_LIST_UNREADABLE: Final = (
    "The B4 allow-list file {file} could not be read. Restore it from the repository."
)
ALLOW_LIST_INVALID: Final = "The B4 allow-list file {file} does not match its schema. Fix the file before contacting Moodle."
ALLOW_LIST_DUPLICATE: Final = (
    "The B4 allow-list file {file} lists '{function}' twice. Remove the duplicate."
)
VERSION_NOT_SUPPORTED: Final = "That is not a version B4 supports, so nothing was sent. LearnOps supports Moodle 5.3 only."
TOKEN_NOT_PICKLABLE: Final = (
    "A Token cannot be pickled. Read it from the environment instead."
)
TOKEN_REJECTED: Final = (
    "Moodle site '{site}' rejected the service token. Ask your administrator."
)
PERMISSION_REFUSED: Final = "The service account cannot do this on Moodle site '{site}'. Ask your administrator."
SITE_CANNOT_DO_THIS: Final = (
    "Moodle site '{site}' does not support this. Grade this in Moodle instead."
)
INVALID_PARAMETERS: Final = (
    "The parameters could not be accepted, so nothing was sent to Moodle. Use a mapping of plain "
    "text, numbers, lists and mappings, at most 32 levels deep."
)
INVALID_SITE_SETTING: Final = (
    "The site setting '{field}' is not valid. Use load_site(), or correct that setting."
)
CLIENT_NEEDS_SETTINGS: Final = "MoodleClient needs site settings, not a site name. Use create_client() or load_site()."
CLIENT_NEEDS_TRANSPORT: Final = (
    "MoodleClient needs a transport with a call method. Pass one in tests."
)
CLIENT_NEEDS_ALLOW_LIST: Final = (
    "MoodleClient needs an AllowList. Leave it out to use the B4 contract."
)
LOG_NOT_CLEANED: Final = (
    "A log entry could not be cleaned, so it was removed. Check the calling code."
)
NOT_INTEGRATED: Final = (
    "No Moodle transport was given, so nothing can be sent. Pass HttpTransport(), or a fake "
    "transport in tests."
)
TRANSPORT_PARAMETER_REFUSED: Final = (
    "A parameter cannot be sent to Moodle in its form fields, so nothing was sent. Use lists "
    "instead of sets."
)
INVALID_LIMIT: Final = "{variable} must be a number greater than 0 (whole for bytes). Correct it or leave it unset."
UNREACHABLE: Final = "Moodle site '{site}' did not answer. Try again in a few minutes."
UNEXPECTED: Final = "Moodle site '{site}' gave an answer that could not be understood. Ask your administrator."
COURSE_LOOKUP_ARGUMENTS: Final = (
    "A course lookup needs exactly one of a course id (a whole number from 1) or a shortname that "
    "is not blank, so nothing was sent to Moodle. Pass one of them."
)
COURSE_ANSWER_INVALID: Final = (
    "Moodle's answer to the course lookup could not be understood, or was not the course asked "
    "for. Ask your administrator."
)
DOWNLOAD_ARGUMENTS: Final = (
    "A file download needs the file's path on the site, starting webservice/pluginfile.php/, "
    "and a size limit of 1 byte or more, so nothing was sent to Moodle. Pass the path Moodle "
    "gave for the file."
)
DOWNLOAD_NOT_SUPPORTED: Final = (
    "This transport cannot download files, so nothing was sent. Use HttpTransport, or a fake "
    "transport with a download method in tests."
)
ASSIGNMENT_READ_ARGUMENTS: Final = (
    "Reading assignments needs a course id, and reading submissions a list of different "
    "assignment ids, each a whole number from 1, so nothing was sent to Moodle. Pass them."
)
READ_ANSWER_INVALID: Final = (
    "Moodle's answer about assignments or submissions could not be understood, so none of it was "
    "used. Ask your administrator."
)
FILE_NOT_FOUND: Final = (
    "Moodle site '{site}' has no file at that path any more, so nothing was downloaded. Fetch the "
    "submission again."
)

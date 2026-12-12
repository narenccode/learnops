"""User-facing strings of the audit-log writer (PRD UI-05, root CLAUDE.md section 6).

Each message says what happened and what to do next. None repeats a value, an identifier or the text
of a database error: any of them can hold a name or a secret (PRD OPS-04).
"""

BAD_TEXT = (
    "An audit entry field is empty, too long, not text, or has a character it may not have. "
    "Check the module, actor, action, issuer and course values the code passes, and try again."
)
BAD_MODULE = (
    "The audit module must be lower-case letters, digits and underscores, starting with a letter "
    "(at most 100). Pass the module's own name, such as video, and try again."
)
BAD_ACTION = (
    "The audit action must be lower-case letters, digits, dots, underscores and hyphens, starting "
    "with a letter (at most 100), such as lesson.approve. Fix the action name and try again."
)
BAD_ACTOR = (
    "The audit actor must be a person's LTI sub or system: followed by a worker name made of letters, "
    "digits, dots, underscores and hyphens. Pass one of those and try again."
)
ISSUER_NEEDED = (
    "A person's audit entry and a course both need the issuer that the sub and the course came from. "
    "Pass the issuer from the LTI launch, or make the actor a system: worker with no course, and try again."
)
BAD_OBJECT_IDS = (
    "The audit object_ids must be at most 20 identifiers: a lower-case key and an integer or a short "
    "identifier of letters, digits and . _ : / - only. Names, titles and text do not belong in an audit "
    "entry; pass identifiers and try again."
)
WRITE_FAILED = (
    "The audit entry could not be written ({error}). Treat the action as not audited: roll back or "
    "stop, check the database connection and its permission to insert into shared.audit_log, and try again."
)

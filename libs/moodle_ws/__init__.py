"""Shared Moodle web-services client (PRD B4). Only reads were tried on a lab site (README).

    from moodle_ws import HttpTransport, create_client
    client = create_client("moodle53", HttpTransport())
    client.call("mod_assign_get_assignments", params)

Every web-services call in LearnOps goes through MoodleClient. See README.md in this folder.
"""

from . import messages
from .assignments import (
    Assignment,
    OnlineText,
    Submission,
    SubmittedFile,
    get_assignments,
    get_submissions,
)
from .allowlist import AllowList, load_allowlist
from .client import MoodleClient, create_client
from .config import Site, SiteSettings, load_site
from .courses import Course, find_course
from .errors import (
    FileNotFound,
    FunctionNotAllowed,
    GradeWriteNotAllowed,
    InvalidParameters,
    MoodleConfigError,
    MoodleError,
    MoodleUnreachable,
    NotSupported,
    PermissionDenied,
    TokenInvalid,
    UnexpectedResponse,
    WorkflowStateNotAllowed,
)
from .grade_write import (
    GradeBefore,
    Outcome,
    WriteContext,
    WriteResult,
    grading_status,
    read_grade_before,
    read_write_context,
    result_for,
    stored_grade_matches,
    write_draft_grade,
)
from .grades import grade_in_range, parse_grade
from .http_transport import HttpTransport, TransportLimits, load_limits
from .redact import RedactingFilter, redact, safe_url, sanitize, sanitize_value
from .secrets import Token
from .transport import MoodleTransport

__all__ = [
    "AllowList",
    "Assignment",
    "OnlineText",
    "Submission",
    "SubmittedFile",
    "Course",
    "FileNotFound",
    "FunctionNotAllowed",
    "GradeBefore",
    "GradeWriteNotAllowed",
    "HttpTransport",
    "InvalidParameters",
    "MoodleClient",
    "MoodleConfigError",
    "MoodleError",
    "MoodleTransport",
    "MoodleUnreachable",
    "NotSupported",
    "Outcome",
    "PermissionDenied",
    "RedactingFilter",
    "Site",
    "SiteSettings",
    "Token",
    "TokenInvalid",
    "TransportLimits",
    "UnexpectedResponse",
    "WorkflowStateNotAllowed",
    "WriteContext",
    "WriteResult",
    "create_client",
    "find_course",
    "get_assignments",
    "get_submissions",
    "grade_in_range",
    "grading_status",
    "load_allowlist",
    "load_limits",
    "load_site",
    "messages",
    "parse_grade",
    "read_grade_before",
    "read_write_context",
    "redact",
    "result_for",
    "safe_url",
    "sanitize",
    "sanitize_value",
    "stored_grade_matches",
    "write_draft_grade",
]

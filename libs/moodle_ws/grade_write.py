"""One draft-grade write with its checks and read-back (B4 §3, §3a rules R1 to R11, §3b).

This is the single-learner building block. Looping over learners, the mentor's approval and what
happens after a NOT_VERIFIED result belong to the grading module (FR-G-01, FR-G-06, Release 4), not
here. Outcomes the caller decides itself (no submission, no grade, suspended) have their own values
so they are never mixed up with success (R5, R10); `result_for()` builds them.

Every grade write goes through write_draft_grade: MoodleClient.call() refuses
mod_assign_save_grade, and the only sender is the one MoodleClient.write_draft_grade creates for a
single call of _checked_write, after which it cannot send again (client.py).

Fail-closed rules the guide decided on PR #72 (15 Nov; B4 R12 to R14, documented in README.md):
* a state that cannot be read, or one this library does not know: REFUSED_STATE_UNKNOWN (R12);
* marking workflow off (state `graded` / `notgraded`): REFUSED_WORKFLOW_OFF (R13), nothing sent,
  because the grade could reach the gradebook and the learner at once (PRD B4 draft rule; lab check 4);
* a write whose answer was lost but whose read-back matches: NEEDS_MENTOR_CONFIRMATION, not
  success, until the mentor confirms it (R14, following R11: the mentor decides).

The guide's rules of 26 Nov (#112; B4 R16 to R18), each refused before anything is sent:
* R16: mod_assign_get_grades is read before the write; a learner with a grade of 0 or more is
  REFUSED_ALREADY_GRADED. No row, an empty or null value, or a negative value is no grade. Grades
  that cannot be read are REFUSED_STATE_UNKNOWN (fail closed; no new outcome name). get_grades
  returns only the latest attempt's row (B4 §6a), so the write must be to the latest attempt, read
  from the status answer; any other or unreadable attempt is REFUSED_STATE_UNKNOWN (review on #344);
* R17: a feedback comment when the assignment's comments are off is REFUSED_COMMENTS_OFF. A
  parameter name holding `[` or `]` (a flat `plugindata[...]` name) is InvalidParameters, so a
  comment cannot pass R17 under another spelling (review on #344);
* R18: a course or assignment in separate-groups mode is REFUSED_GROUP_MODE.
R17 and R18 come from a WriteContext, read once per assignment by read_write_context().

The response fields read here (`lastattempt.gradingstatus`; `assignments[].grades[]` with
`userid`, `attemptnumber`, `grade`; `warnings[]`) come from the Moodle 4.5 and 5.3 source (B4 §6a,
§7). They are NOT verified on a lab site (lab checks 12 and 13). `lastattempt.submission.attemptnumber`
(or `teamsubmission` for a team assignment) was seen in the 5.3 lab answers of 7 Dec 2026.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from . import messages
from .client import (
    ATTEMPT_PARAMETER,
    GRADE_PARAMETER,
    READY_FOR_RELEASE,
    RELEASED,
    MoodleClient,
    _copy_params,
    is_explicit_attempt,
)
from .errors import (
    InvalidParameters,
    MoodleError,
    MoodleUnreachable,
    NotSupported,
    PermissionDenied,
    TokenInvalid,
    UnexpectedResponse,
)
from .grades import grade_in_range, parse_grade

GET_SUBMISSION_STATUS: Final = "mod_assign_get_submission_status"
GET_GRADES: Final = "mod_assign_get_grades"
# R3: a learner already in one of these states is never written to.
LOCKED_STATES: Final = frozenset({READY_FOR_RELEASE, RELEASED})
# Marking-workflow states a draft may be written over (Moodle source, B4 §7: the workflow state
# when marking workflow is on, `notmarked` when empty). Not lab-verified (lab check 4).
WRITABLE_STATES: Final = frozenset(
    {"notmarked", "inmarking", "readyforreview", "inreview"}
)
# What gradingstatus is when marking workflow is off (B4 §7). Fail closed: never written to.
WORKFLOW_OFF_STATES: Final = frozenset({"graded", "notgraded"})
GET_COURSE: Final = "core_course_get_courses_by_field"
GET_CONTENTS: Final = "core_course_get_contents"
GET_ASSIGNMENTS: Final = "mod_assign_get_assignments"
SEPARATE_GROUPS: Final = 1  # Moodle's SEPARATEGROUPS; 0 is no groups, 2 visible groups
NO_GRADES_WARNING: Final = "3"  # "No grades found" for an assignment (lab, 7 Dec 2026)
COMMENT_PLUGIN_DATA: Final = "assignfeedbackcomments_editor"  # B4 §2, lab check 1


class Outcome(StrEnum):
    """What happened to one learner. Only VERIFIED is success (R10)."""

    VERIFIED = "verified"
    NOT_VERIFIED = "not_verified"  # R8, R11: written or maybe written, not confirmed
    REFUSED_LOCKED = "refused_locked"  # R3: nothing sent
    REFUSED_OUT_OF_RANGE = "refused_out_of_range"  # R9: nothing sent
    # B4 R12 and R13 (guide, PR #72): refused before anything is sent.
    REFUSED_STATE_UNKNOWN = "refused_state_unknown"
    REFUSED_WORKFLOW_OFF = "refused_workflow_off"
    # B4 R14 (guide, PR #72): the answer was lost, the read-back matches; the mentor confirms.
    NEEDS_MENTOR_CONFIRMATION = "needs_mentor_confirmation"
    # B4 R16 to R18 (guide, #112, 26 Nov): refused before anything is sent.
    REFUSED_ALREADY_GRADED = "refused_already_graded"
    REFUSED_COMMENTS_OFF = "refused_comments_off"
    REFUSED_GROUP_MODE = "refused_group_mode"
    ACCESS_DENIED = "access_denied"  # R10
    NO_SUBMISSION = "no_submission"  # R10, decided by the caller
    NO_GRADE = "no_grade"  # R10, decided by the caller
    SKIPPED_SUSPENDED = "skipped_suspended"  # R5, decided by the caller


_MESSAGES: Final = {
    Outcome.VERIFIED: messages.OUTCOME_VERIFIED,
    Outcome.NOT_VERIFIED: messages.OUTCOME_NOT_VERIFIED,
    Outcome.REFUSED_LOCKED: messages.OUTCOME_REFUSED_LOCKED,
    Outcome.REFUSED_OUT_OF_RANGE: messages.OUTCOME_REFUSED_OUT_OF_RANGE,
    Outcome.REFUSED_STATE_UNKNOWN: messages.OUTCOME_REFUSED_STATE_UNKNOWN,
    Outcome.REFUSED_WORKFLOW_OFF: messages.OUTCOME_REFUSED_WORKFLOW_OFF,
    Outcome.NEEDS_MENTOR_CONFIRMATION: messages.OUTCOME_NEEDS_MENTOR_CONFIRMATION,
    Outcome.REFUSED_ALREADY_GRADED: messages.OUTCOME_REFUSED_ALREADY_GRADED,
    Outcome.REFUSED_COMMENTS_OFF: messages.OUTCOME_REFUSED_COMMENTS_OFF,
    Outcome.REFUSED_GROUP_MODE: messages.OUTCOME_REFUSED_GROUP_MODE,
    Outcome.ACCESS_DENIED: messages.OUTCOME_ACCESS_DENIED,
    Outcome.NO_SUBMISSION: messages.OUTCOME_NO_SUBMISSION,
    Outcome.NO_GRADE: messages.OUTCOME_NO_GRADE,
    Outcome.SKIPPED_SUSPENDED: messages.OUTCOME_SKIPPED_SUSPENDED,
}
_CALLER_OUTCOMES: Final = frozenset(
    {Outcome.NO_SUBMISSION, Outcome.NO_GRADE, Outcome.SKIPPED_SUSPENDED}
)


@dataclass(frozen=True)
class WriteResult:
    outcome: Outcome
    message: str
    # True once mod_assign_save_grade was handed to the transport, whatever came back.
    write_sent: bool = False
    # True if Moodle's answer to the write was lost or failed (R11): the mentor decides next.
    uncertain: bool = False

    @property
    def succeeded(self) -> bool:
        return self.outcome is Outcome.VERIFIED


def _result(
    outcome: Outcome, *, write_sent: bool = False, uncertain: bool = False
) -> WriteResult:
    text = (
        messages.OUTCOME_UNCERTAIN
        if uncertain and outcome is Outcome.NOT_VERIFIED
        else None
    )
    return WriteResult(outcome, text or _MESSAGES[outcome], write_sent, uncertain)


def result_for(outcome: Outcome) -> WriteResult:
    """A result for an outcome the caller decides without writing (R5, R10)."""
    if outcome not in _CALLER_OUTCOMES:
        raise ValueError(
            "only no_submission, no_grade and skipped_suspended are set by callers"
        )
    return _result(outcome)


def _is_id(value: object) -> bool:
    return type(value) is int and value > 0


def grading_status(answer: object) -> str | None:
    """`lastattempt.gradingstatus` from a mod_assign_get_submission_status answer, or None.

    Moodle leaves `lastattempt` out when the learner lacks viewownsubmissionsummary (R6)."""
    if not isinstance(answer, Mapping):
        return None
    last = answer.get("lastattempt")
    if not isinstance(last, Mapping):
        return None
    status = last.get("gradingstatus")
    return status if isinstance(status, str) else None


def latest_attempt(answer: object) -> int | None:
    """The learner's latest attempt number from a mod_assign_get_submission_status answer, or None.

    Read from `lastattempt.submission`, or `lastattempt.teamsubmission` for a team assignment (both
    shapes seen on the 5.3 lab, 7 Dec 2026). If both are present they must agree."""
    if not isinstance(answer, Mapping):
        return None
    last = answer.get("lastattempt")
    if not isinstance(last, Mapping):
        return None
    numbers: list[int] = []
    for key in ("submission", "teamsubmission"):
        part = last.get(key)
        if part is None:
            continue
        number = part.get("attemptnumber") if isinstance(part, Mapping) else None
        if not is_explicit_attempt(number):
            return None
        assert isinstance(number, int)  # for mypy
        numbers.append(number)
    if not numbers or any(number != numbers[0] for number in numbers):
        return None
    return numbers[0]


def _rows(value: object) -> list[Mapping[str, Any]] | None:
    if not isinstance(value, list) or not all(
        isinstance(row, Mapping) for row in value
    ):
        return None
    return value


def stored_grade_matches(
    answer: object, assignmentid: int, userid: int, attemptnumber: int, grade: object
) -> bool:
    """B4 §3b, on a mod_assign_get_grades answer. Anything unexpected is False (not verified).

    Stricter than §3b in two places, on purpose: any warning at all fails the check, because a
    warning's link to an assignment is not verified; and the `warnings` field must be present and
    an empty list, because an answer without it is incomplete and cannot confirm a stored grade."""
    if not isinstance(answer, Mapping):
        return False
    # No default: a missing field must fail (fail closed).
    warnings = answer.get("warnings")
    if not isinstance(warnings, list) or warnings:
        return False
    assignments = _rows(answer.get("assignments"))
    if assignments is None:
        return False
    entries = [a for a in assignments if _same_id(a.get("assignmentid"), assignmentid)]
    if len(entries) != 1:
        return False
    grades = _rows(entries[0].get("grades"))
    if grades is None:
        return False
    rows = [g for g in grades if _same_id(g.get("userid"), userid)]
    if len(rows) != 1:
        return False
    row = rows[0]
    if (
        type(row.get("attemptnumber")) is not int
        or row["attemptnumber"] != attemptnumber
    ):
        return False
    stored = parse_grade(row.get("grade"))
    sent = parse_grade(grade)
    return stored is not None and sent is not None and stored >= 0 and stored == sent


def _same_id(value: object, expected: int) -> bool:
    # type() and not isinstance(): True == 1 in Python, but True is not an id.
    return type(value) is int and value == expected


def _read_back(
    client: MoodleClient,
    assignmentid: int,
    userid: int,
    attemptnumber: int,
    grade: object,
) -> bool:
    """§3 conditions 1 and 2. Any failure to read is False (R8); nothing is written here."""
    try:
        status = client.call(
            GET_SUBMISSION_STATUS, {"assignid": assignmentid, "userid": userid}
        )
        grades = client.call(GET_GRADES, {"assignmentids": [assignmentid]})
    except MoodleError:
        return False
    return grading_status(status) == READY_FOR_RELEASE and stored_grade_matches(
        grades, assignmentid, userid, attemptnumber, grade
    )


@dataclass(frozen=True)
class GradeBefore:
    """The learner's grade and marking state as read before a write, kept so a mentor can undo
    the write by hand (grading design §10.1, call order step 1). Read only; nothing is written.

    `grade` is the stored grade as Moodle gave it, None for no grade; `grade_read` is False when
    the grades could not be read, so None then means "not known". `state` is the marking-workflow
    state, None when it could not be read. The feedback comment is not read: no B4 function returns
    it before release (lab check 6, 25 Nov 2026)."""

    grade: str | None
    grade_read: bool
    state: str | None


def read_grade_before(
    client: MoodleClient, assignmentid: int, userid: int
) -> GradeBefore:
    """Two reads (submission status, grades). A read that fails leaves its field unknown: this is
    a record for the mentor, and the write's own checks still fail closed."""
    if not (_is_id(assignmentid) and _is_id(userid)):
        raise InvalidParameters(messages.INVALID_PARAMETERS)
    try:
        state = grading_status(
            client.call(
                GET_SUBMISSION_STATUS, {"assignid": assignmentid, "userid": userid}
            )
        )
    except MoodleError:
        state = None
    try:
        answer = client.call(GET_GRADES, {"assignmentids": [assignmentid]})
    except MoodleError:
        return GradeBefore(None, False, state)
    has_grade = _has_grade(answer, assignmentid, userid)
    if has_grade is None:
        return GradeBefore(None, False, state)
    if not has_grade:
        return GradeBefore(None, True, state)
    return GradeBefore(_stored_grade(answer, assignmentid, userid), True, state)


def _stored_grade(answer: Mapping[str, Any], assignmentid: int, userid: int) -> str:
    """The learner's grade of 0 or more, as text; only called after _has_grade found one."""
    for entry in _rows(answer.get("assignments")) or []:
        if _same_id(entry.get("assignmentid"), assignmentid):
            for row in _rows(entry.get("grades")) or []:
                number = (
                    parse_grade(row.get("grade"))
                    if row.get("userid") == userid
                    else None
                )
                if number is not None and number >= 0:
                    return str(number)
    raise UnexpectedResponse(messages.UNEXPECTED.format(site="Moodle"))


@dataclass(frozen=True)
class WriteContext:
    """What R17 and R18 need about one assignment. Build it with read_write_context()."""

    course_id: int
    assignment_id: int
    comments_enabled: bool
    separate_groups: (
        bool  # also True when the group mode could not be read (fail closed)
    )


def read_write_context(
    client: MoodleClient, course_id: int, assignment_id: int
) -> WriteContext:
    """Three reads, once per assignment: the course's group mode, the assignment's own group mode
    (in the course contents) and its feedback-comments setting. Raises UnexpectedResponse if the
    course or the assignment is not in the answers, and what the client raises."""
    if not (_is_id(course_id) and _is_id(assignment_id)):
        raise InvalidParameters(messages.INVALID_PARAMETERS)
    course = _one(
        _listed(
            client.call(GET_COURSE, {"field": "id", "value": course_id}), "courses"
        ),
        lambda row: _same_id(row.get("id"), course_id),
    )
    modules = [
        module
        for section in _list_of_maps(client.call(GET_CONTENTS, {"courseid": course_id}))
        for module in _list_of_maps(section.get("modules"))
    ]
    module = _one(
        modules,
        lambda row: row.get("modname") == "assign"
        and _same_id(row.get("instance"), assignment_id),
    )
    courses = _listed(
        client.call(GET_ASSIGNMENTS, {"courseids": [course_id]}), "courses"
    )
    assignments = _one(courses, lambda row: _same_id(row.get("id"), course_id))
    assignment = _one(
        _list_of_maps(assignments.get("assignments")),
        lambda row: _same_id(row.get("id"), assignment_id),
    )
    modes = (course.get("groupmode"), module.get("groupmode"))
    return WriteContext(
        course_id=course_id,
        assignment_id=assignment_id,
        comments_enabled=_comments_enabled(assignment.get("configs")),
        separate_groups=not all(type(mode) is int for mode in modes)
        or SEPARATE_GROUPS in modes,
    )


def _list_of_maps(value: object) -> list[Mapping[str, Any]]:
    rows = _rows(value)
    if rows is None:
        raise UnexpectedResponse(messages.UNEXPECTED.format(site="Moodle"))
    return rows


def _listed(answer: object, key: str) -> list[Mapping[str, Any]]:
    """`answer[key]` of an answer whose `warnings` is an empty list."""
    if not isinstance(answer, Mapping) or answer.get("warnings") != []:
        raise UnexpectedResponse(messages.UNEXPECTED.format(site="Moodle"))
    return _list_of_maps(answer.get(key))


def _one(
    rows: list[Mapping[str, Any]], wanted: Callable[[Mapping[str, Any]], bool]
) -> Mapping[str, Any]:
    found = [row for row in rows if wanted(row)]
    if len(found) != 1:
        raise UnexpectedResponse(messages.UNEXPECTED.format(site="Moodle"))
    return found[0]


def _comments_enabled(configs: object) -> bool:
    """Only an explicit "1" counts as on; anything else is off, so R17 fails closed."""
    for item in _rows(configs) or []:
        if (
            item.get("plugin") == "comments"
            and item.get("subtype") == "assignfeedback"
            and item.get("name") == "enabled"
        ):
            return item.get("value") == "1"
    return False


def _has_grade(answer: object, assignmentid: int, userid: int) -> bool | None:
    """R16 on a mod_assign_get_grades answer: True if the learner has a grade of 0 or more, False
    for no grade, None if the answer cannot be read. A "no grades" warning (code 3) for this
    assignment is no grade (lab, 7 Dec 2026); any other warning is unreadable."""
    if not isinstance(answer, Mapping):
        return None
    warnings, assignments = (
        _rows(answer.get("warnings")),
        _rows(answer.get("assignments")),
    )
    if warnings is None or assignments is None:
        return None
    if any(
        str(w.get("warningcode")) != NO_GRADES_WARNING
        or not _same_id(w.get("itemid"), assignmentid)
        for w in warnings
    ):
        return None
    entries = [a for a in assignments if _same_id(a.get("assignmentid"), assignmentid)]
    if len(entries) > 1:
        return None
    grades = _rows(entries[0].get("grades")) if entries else []
    if grades is None:
        return None
    has_grade = False
    for row in grades:
        if type(row.get("userid")) is not int:
            return None
        if row["userid"] != userid:
            continue
        value = row.get("grade")
        if value is None or (isinstance(value, str) and not value.strip()):
            continue  # a cleared grade
        number = parse_grade(value)
        if number is None:
            return None
        has_grade = has_grade or number >= 0
    return has_grade


def write_draft_grade(
    client: MoodleClient,
    params: Mapping[str, Any],
    max_grade: object,
    context: WriteContext,
) -> WriteResult:
    """Write one mentor-approved draft grade, at most once, and read it back.

    The same as client.write_draft_grade(params, max_grade, context); see _checked_write."""
    return client.write_draft_grade(params, max_grade, context)


def _checked_write(
    client: MoodleClient,
    params: Mapping[str, Any],
    max_grade: object,
    context: WriteContext,
    send: Callable[[Mapping[str, Any]], Any],
) -> WriteResult:
    """Every check, the one send and the read-back. `send` is the single-use sender that
    MoodleClient.write_draft_grade creates; nothing else can supply one that reaches Moodle.

    `params` are the mod_assign_save_grade parameters (PRD B4 table). They are copied once, and
    every check below and the write itself use that copy. `max_grade` is the assignment's maximum
    grade, which the caller reads from the assignment (lab check 2). The write is never repeated
    (R8, R11).
    """
    values = _copy_params(params)
    assignmentid = values.get("assignmentid")
    userid = values.get("userid")
    attemptnumber = values.get(ATTEMPT_PARAMETER)
    grade = values.get(GRADE_PARAMETER)
    if not (
        _is_id(assignmentid) and _is_id(userid) and is_explicit_attempt(attemptnumber)
    ):
        raise InvalidParameters(messages.INVALID_PARAMETERS)
    assert isinstance(assignmentid, int) and isinstance(userid, int)  # for mypy
    assert isinstance(attemptnumber, int)
    if not isinstance(context, WriteContext) or context.assignment_id != assignmentid:
        raise InvalidParameters(messages.WRITE_CONTEXT_REQUIRED)

    # R9: before anything is sent. Moodle would silently ignore an out-of-range grade.
    if not grade_in_range(grade, max_grade):
        return _result(Outcome.REFUSED_OUT_OF_RANGE)
    # R18, then R17: known from the context, so no call is made.
    if context.separate_groups:
        return _result(Outcome.REFUSED_GROUP_MODE)
    plugindata = values.get("plugindata")
    _refuse_flat_names(values, plugindata)
    if isinstance(plugindata, Mapping) and COMMENT_PLUGIN_DATA in plugindata:
        if not context.comments_enabled:
            return _result(Outcome.REFUSED_COMMENTS_OFF)

    # R3 and marking workflow: read the current state first; only a known, unlocked
    # marking-workflow state is written to.
    try:
        before = client.call(
            GET_SUBMISSION_STATUS, {"assignid": assignmentid, "userid": userid}
        )
    except PermissionDenied:
        return _result(Outcome.ACCESS_DENIED)
    except MoodleError:
        return _result(Outcome.REFUSED_STATE_UNKNOWN)
    refusal = _refusal_for_state(grading_status(before))
    if refusal is not None:
        return _result(refusal)
    # R16 sees only the latest attempt's grade (get_grades, B4 §6a). A write to an earlier attempt
    # could replace a grade R16 cannot see, so only the latest attempt is written to.
    if latest_attempt(before) != attemptnumber:
        return _result(Outcome.REFUSED_STATE_UNKNOWN)

    # R16: read before write. A mentor's own unreleased grade is never replaced.
    try:
        stored = client.call(GET_GRADES, {"assignmentids": [assignmentid]})
    except PermissionDenied:
        return _result(Outcome.ACCESS_DENIED)
    except MoodleError:
        return _result(Outcome.REFUSED_STATE_UNKNOWN)
    has_grade = _has_grade(stored, assignmentid, userid)
    if has_grade is None:
        return _result(Outcome.REFUSED_STATE_UNKNOWN)
    if has_grade:
        return _result(Outcome.REFUSED_ALREADY_GRADED)

    try:
        send(values)
    except (PermissionDenied, TokenInvalid):
        # Moodle answered and refused; the write is not repeated.
        return _result(Outcome.ACCESS_DENIED, write_sent=True)
    except MoodleError as error:
        if not _reached_transport(error):
            raise  # a pre-send guard refused it: nothing was sent
        # R11: the outcome is unknown. Read back once, never write again; the mentor decides.
        matched = _read_back(client, assignmentid, userid, attemptnumber, grade)
        outcome = Outcome.NEEDS_MENTOR_CONFIRMATION if matched else Outcome.NOT_VERIFIED
        return _result(outcome, write_sent=True, uncertain=True)

    # R3 still applies after the write: the state can change between the check and the write.
    verified = _read_back(client, assignmentid, userid, attemptnumber, grade)
    return _result(
        Outcome.VERIFIED if verified else Outcome.NOT_VERIFIED, write_sent=True
    )


def _refuse_flat_names(values: Mapping[str, Any], plugindata: object) -> None:
    """R17 looks for the comment in a `plugindata` mapping. The transport sends a flat name such as
    `plugindata[assignfeedbackcomments_editor][text]` as it is, and Moodle reads it as the same
    comment, so a name holding a bracket is refused, at the top and inside `plugindata`."""
    names = list(values)
    if plugindata is not None:
        if not isinstance(plugindata, Mapping):
            raise InvalidParameters(messages.FLAT_PARAMETER_NAMES)
        names.extend(plugindata)
    if any("[" in str(name) or "]" in str(name) for name in names):
        raise InvalidParameters(messages.FLAT_PARAMETER_NAMES)


def _refusal_for_state(state: str | None) -> Outcome | None:
    """None if a draft may be written over this state; otherwise why not (fail closed)."""
    if state in WRITABLE_STATES:
        return None
    if state in LOCKED_STATES:
        return Outcome.REFUSED_LOCKED
    if state in WORKFLOW_OFF_STATES:
        return Outcome.REFUSED_WORKFLOW_OFF
    return Outcome.REFUSED_STATE_UNKNOWN


def _reached_transport(error: MoodleError) -> bool:
    """The classes call() raises for a failure at or after the transport (client.py), apart from
    the two handled as access failures. Every other class is a pre-send guard."""
    return isinstance(error, MoodleUnreachable | UnexpectedResponse | NotSupported)

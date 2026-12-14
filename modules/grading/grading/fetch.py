"""The fetch rules (FR-G-01): which assignments and submissions a fetch takes, and what it reads.

Pure functions on the typed models of libs/moodle_ws. Grading's own rules apply here, not in the
library (design §4.1 "Moodle semantics"; the guide on #302, 7 Dec 2026: a Scale assignment is
refused with a message and the mentor grades it in Moodle):
* a team-submission assignment is not graded by this tool;
* the grade type must be points (Scale or no grade is refused);
* an assignment whose description Moodle does not show yet is skipped (no marking table to read);
* marking workflow off is skipped, because no draft could be written to it (B4 R13);
* the marking table (B1.3) is read from the description with the shared reader in libs/contracts
  (PRD EXT-09: one form, one parser). A description that is not HTML, has no table, has a table
  outside the exact form, or whose table total is not the assignment's maximum grade is skipped
  with the reason: the write would refuse the last (design, grade composition:
  `grade_scale_mismatch`), so the plan never offers it;
* only submitted work is graded; a draft or new row is listed as not submitted;
* a submission already `readyforrelease` or `released` is listed with its state and not graded, and
  a state the write could not write over is listed as unknown: the same states as the guarded write
  (B4 R3, R12; libs/moodle_ws grade_write), so the plan never shows a learner the write would refuse
  for its state (review on #397). A mentor's own unreleased grade (R16) is not in this answer.

Not read yet, and said so in the plan: the report file (the download exists in libs/moodle_ws
since #322; using it is the next part of FR-G-01).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from contracts import MarkingTable, TableProblem, read_marking_table_html
from moodle_ws import Assignment, Course, Submission
from moodle_ws.grade_write import LOCKED_STATES, WRITABLE_STATES

from .submission_content import (
    REPORT_FILES,
    NotDefinedInV1,
    read_submission_content,
)

AssignmentStatus = Literal[
    "to_grade",
    "team_submission",
    "not_points",
    "no_grade",
    "description_hidden",
    "workflow_off",
    "description_not_html",
    "table_missing",
    "table_invalid",
    "grade_scale_mismatch",
]
SubmissionStatus = Literal[
    "to_grade", "not_submitted", "ready_for_release", "released", "state_unknown"
]
# Moodle's workflow state -> the plan's status, for a submitted row the write would refuse (R3).
_LOCKED_STATUS: Final[Mapping[str, SubmissionStatus]] = {
    "readyforrelease": "ready_for_release",
    "released": "released",
}
# Moodle's text formats: 1 is FORMAT_HTML (what the 5.3 editor sends), 2 is FORMAT_PLAIN.
HTML_FORMAT: Final = 1
TEXT_FORMATS: Final[Mapping[int, Literal["html", "plain"]]] = {
    HTML_FORMAT: "html",
    2: "plain",
}
PARTS: Final = ("repository", "demo", "report")


@dataclass(frozen=True)
class SubmissionPlan:
    user_id: int
    attempt_number: int
    status: SubmissionStatus
    parts: Mapping[str, str]  # part -> "found" or a reason code; empty if not submitted


@dataclass(frozen=True)
class AssignmentPlan:
    assignment_id: int
    cmid: int
    name: str
    max_grade: int
    status: AssignmentStatus
    # The table read, when it was read (also for a total that does not match the maximum grade).
    marking_table: MarkingTable | None
    table_problem: TableProblem | None  # why the table is outside the exact form
    submissions: tuple[SubmissionPlan, ...]


@dataclass(frozen=True)
class FetchPlan:
    course: Course
    assignments: tuple[AssignmentPlan, ...]

    def assignment_ids_to_read(self) -> list[int]:
        return [a.assignment_id for a in self.assignments if a.status == "to_grade"]

    @property
    def assignment_count(self) -> int:
        return len(self.assignments)

    @property
    def to_grade_count(self) -> int:
        return len(self.assignment_ids_to_read())

    @property
    def submission_count(self) -> int:
        return sum(
            1 for a in self.assignments for s in a.submissions if s.status == "to_grade"
        )


def plan_fetch(
    course: Course,
    assignments: Sequence[Assignment],
    submissions: Mapping[int, Sequence[Submission]],
) -> FetchPlan:
    """The plan for one course. `submissions` holds the rows of the assignments to grade."""
    plans = []
    for assignment in assignments:
        status = assignment_status(assignment)
        table: MarkingTable | None = None
        if status == "to_grade":
            status, table = read_table(assignment)
        rows: tuple[SubmissionPlan, ...] = ()
        if status == "to_grade":
            rows = tuple(
                _submission_plan(s) for s in submissions.get(assignment.id, ())
            )
        plans.append(
            AssignmentPlan(
                assignment_id=assignment.id,
                cmid=assignment.cmid,
                name=assignment.name,
                max_grade=assignment.max_grade,
                status=status,
                marking_table=table
                if table is not None and table.kind == "table"
                else None,
                table_problem=table.problem if table is not None else None,
                submissions=rows,
            )
        )
    return FetchPlan(course, tuple(plans))


def assignment_status(assignment: Assignment) -> AssignmentStatus:
    """The first reason that stops grading, in a fixed order, or "to_grade". The marking table is
    read after these (`read_table`): each of them is cheaper and needs no parsing."""
    if assignment.team_submission:
        return "team_submission"
    if assignment.grading_type == "scale":
        return "not_points"
    if assignment.grading_type != "points":
        return "no_grade"
    if assignment.description is None:
        return "description_hidden"
    if not assignment.marking_workflow:
        return "workflow_off"
    return "to_grade"


def read_table(
    assignment: Assignment,
) -> tuple[AssignmentStatus, MarkingTable | None]:
    """The marking table of an assignment that passed `assignment_status`, and "to_grade" or the
    reason it cannot be graded."""
    if assignment.description is None or assignment.description_format != HTML_FORMAT:
        return "description_not_html", None
    table = read_marking_table_html(assignment.description)
    if table.kind == "none":
        return "table_missing", table
    if table.kind != "table":
        return "table_invalid", table
    if table.points_total != assignment.max_grade:
        return "grade_scale_mismatch", table
    return "to_grade", table


def _submission_plan(submission: Submission) -> SubmissionPlan:
    status = submission_status(submission)
    parts = _parts(submission) if status == "to_grade" else {}
    return SubmissionPlan(submission.user_id, submission.attempt_number, status, parts)


def submission_status(submission: Submission) -> SubmissionStatus:
    """Submitted work in a state a draft may be written over is "to_grade"; anything else says why
    not. The states are the guarded write's own, so the two never disagree."""
    if submission.status != "submitted":
        return "not_submitted"
    state = submission.grading_status
    if state in LOCKED_STATES:
        return _LOCKED_STATUS[state]
    if state not in WRITABLE_STATES:
        return "state_unknown"
    return "to_grade"


def _parts(submission: Submission) -> dict[str, str]:
    text = ""
    kind: Literal["html", "plain"] = "plain"
    if submission.online_text is not None:
        format_ = TEXT_FORMATS.get(submission.online_text.format)
        if format_ is None:
            return dict.fromkeys(PARTS, "text_format_not_read")
        text, kind = submission.online_text.text, format_
    try:
        content = read_submission_content(text, kind, {})  # no file is downloaded yet
    except NotDefinedInV1 as refused:
        return dict.fromkeys(PARTS, f"not_defined_{refused.reason}")
    found: dict[str, str] = {
        "repository": content.repository.error or "found",
        "demo": content.demo.error or "found",
        "report": content.report.error or "found",
    }
    has_report_file = any(f.name in REPORT_FILES for f in submission.files)
    if found["report"] == "field_missing" and has_report_file:
        found["report"] = "report_file_not_downloaded"
    return found

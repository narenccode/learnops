"""The fetch rules (FR-G-01): which assignments and submissions a fetch takes, and what it reads.

Pure functions on the typed models of libs/moodle_ws. Grading's own rules apply here, not in the
library (design §4.1 "Moodle semantics"; the guide on #302, 7 Dec 2026: a Scale assignment is
refused with a message and the mentor grades it in Moodle):
* a team-submission assignment is not graded by this tool;
* the grade type must be points (Scale or no grade is refused);
* an assignment whose description Moodle does not show yet is skipped (no marking table to read);
* marking workflow off is skipped, because no draft could be written to it (B4 R13);
* only submitted work is graded; a draft or new row is listed as not submitted.

Not read yet, and said so in the plan: the marking table (Moodle sends it as HTML and the shared
parser reads the Markdown form of B1.3 only) and the report file (no download on `main` yet).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from moodle_ws import Assignment, Course, Submission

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
]
SubmissionStatus = Literal["to_grade", "not_submitted"]
MarkingTable = Literal["not_read_html", "not_needed"]
# Moodle's text formats: 1 is FORMAT_HTML (what the 5.3 editor sends), 2 is FORMAT_PLAIN.
TEXT_FORMATS: Final[Mapping[int, Literal["html", "plain"]]] = {1: "html", 2: "plain"}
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
    status: AssignmentStatus
    marking_table: MarkingTable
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
                status=status,
                marking_table="not_read_html" if status == "to_grade" else "not_needed",
                submissions=rows,
            )
        )
    return FetchPlan(course, tuple(plans))


def assignment_status(assignment: Assignment) -> AssignmentStatus:
    """The first reason that stops grading, in a fixed order, or "to_grade"."""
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


def _submission_plan(submission: Submission) -> SubmissionPlan:
    if submission.status != "submitted":
        return SubmissionPlan(
            submission.user_id, submission.attempt_number, "not_submitted", {}
        )
    return SubmissionPlan(
        submission.user_id, submission.attempt_number, "to_grade", _parts(submission)
    )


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

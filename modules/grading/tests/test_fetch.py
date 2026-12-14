"""FR-G-01, the fetch rules: which assignments and submissions a fetch takes, and what it reads.

Pure rules on the typed models of libs/moodle_ws; no Moodle is involved. Text is fictional.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from contracts import Criterion, MarkingTable, render_marking_table_html
from grading.fetch import plan_fetch
from moodle_ws import Assignment, Course, OnlineText, Submission, SubmittedFile
from moodle_ws.grade_write import LOCKED_STATES, WRITABLE_STATES

COURSE = Course(id=6, shortname="DEMO", fullname="Demo course")
CRITERIA = (
    Criterion("Working demo", 6, "The demo link opens the app.", ()),
    Criterion("Report", 4, "The report explains two choices.", ()),
)
# Written by Course Studio's own renderer, as an assignment description holds it (FR-S-04).
TABLE_HTML = render_marking_table_html(MarkingTable("table", CRITERIA, 10), 10).html
assert TABLE_HTML is not None
GOOD = Assignment(
    id=32,
    cmid=84,
    course_id=6,
    name="Week 2 project",
    description=f"<p>Build the app.</p>\n{TABLE_HTML}",
    description_format=1,
    max_grade=10,
    grading_type="points",
    marking_workflow=True,
    team_submission=False,
    submission_types=frozenset({"onlinetext", "file"}),
)
TEXT = OnlineText(
    "<p>Repository: https://example.org/r</p><p>Demo: https://example.org/d</p><p>Report: Done.</p>",
    1,
)


def submission(**change: object) -> Submission:
    base = Submission(
        assignment_id=32,
        user_id=21,
        attempt_number=0,
        status="submitted",
        group_id=0,
        time_modified=1795610928,
        grading_status="notmarked",
        online_text=TEXT,
        files=(),
    )
    return replace(base, **change)  # type: ignore[arg-type]


def test_a_points_assignment_with_workflow_on_is_to_be_graded() -> None:
    plan = plan_fetch(COURSE, [GOOD], {32: [submission()]})
    [assignment] = plan.assignments
    assert (assignment.cmid, assignment.status) == (84, "to_grade")
    assert assignment.marking_table is not None
    assert assignment.marking_table.criteria == CRITERIA
    [row] = assignment.submissions
    assert (row.user_id, row.attempt_number, row.status) == (21, 0, "to_grade")
    assert row.parts == {"repository": "found", "demo": "found", "report": "found"}


def test_skipped_assignments_say_why_and_their_submissions_are_not_read() -> None:
    cases = {
        "team_submission": replace(GOOD, id=1, team_submission=True),
        "not_points": replace(GOOD, id=2, grading_type="scale"),
        "no_grade": replace(GOOD, id=3, grading_type="none"),
        "description_hidden": replace(
            GOOD, id=4, description=None, description_format=None
        ),
        "workflow_off": replace(GOOD, id=5, marking_workflow=False),
    }
    plan = plan_fetch(COURSE, list(cases.values()), {})
    assert [a.status for a in plan.assignments] == list(cases)
    assert all(a.submissions == () for a in plan.assignments)
    assert plan.assignment_ids_to_read() == []


def test_the_first_reason_wins() -> None:
    both = replace(GOOD, team_submission=True, grading_type="scale")
    assert plan_fetch(COURSE, [both], {}).assignments[0].status == "team_submission"


def test_only_submitted_work_is_graded() -> None:
    rows = [
        submission(user_id=21),
        submission(user_id=22, status="draft"),
        submission(user_id=23, status="new"),
    ]
    plan = plan_fetch(COURSE, [GOOD], {32: rows})
    assert [(r.user_id, r.status) for r in plan.assignments[0].submissions] == [
        (21, "to_grade"),
        (22, "not_submitted"),
        (23, "not_submitted"),
    ]
    assert plan.assignments[0].submissions[1].parts == {}


@pytest.mark.parametrize(
    ("state", "status"),
    [
        *((state, "to_grade") for state in sorted(WRITABLE_STATES)),
        ("readyforrelease", "ready_for_release"),
        ("released", "released"),
        ("graded", "state_unknown"),  # marking workflow off on this learner
        ("", "state_unknown"),
        ("somethingnew", "state_unknown"),
    ],
)
def test_submitted_work_is_graded_only_in_a_state_the_write_accepts(
    state: str, status: str
) -> None:
    """Review on #397: readyforrelease and released were listed "to grade", though the write
    refuses them (B4 R3). The states are the write's own."""
    plan = plan_fetch(COURSE, [GOOD], {32: [submission(grading_status=state)]})
    row = plan.assignments[0].submissions[0]
    assert row.status == status
    assert (row.parts != {}) is (status == "to_grade")
    assert plan.submission_count == (1 if status == "to_grade" else 0)


def test_every_locked_state_of_the_write_is_not_graded() -> None:
    for state in LOCKED_STATES:
        plan = plan_fetch(COURSE, [GOOD], {32: [submission(grading_status=state)]})
        assert plan.assignments[0].submissions[0].status != "to_grade"


def test_missing_and_repeated_labels_are_reported_by_part() -> None:
    text = OnlineText("Repository: a\nDemo: b\nDemo: c\n", 2)
    row = (
        plan_fetch(COURSE, [GOOD], {32: [submission(online_text=text)]})
        .assignments[0]
        .submissions[0]
    )
    assert row.parts == {
        "repository": "found",
        "demo": "field_repeated",
        "report": "field_missing",
    }


def test_a_report_file_that_is_not_downloaded_yet_is_said_so() -> None:
    text = OnlineText("Repository: a\nDemo: b", 2)
    report = SubmittedFile(
        name="report.md", size=10, mimetype="text/markdown", external=False, path="x"
    )
    row = (
        plan_fetch(
            COURSE, [GOOD], {32: [submission(online_text=text, files=(report,))]}
        )
        .assignments[0]
        .submissions[0]
    )
    assert row.parts["report"] == "report_file_not_downloaded"


def test_no_online_text_misses_every_part() -> None:
    row = (
        plan_fetch(COURSE, [GOOD], {32: [submission(online_text=None)]})
        .assignments[0]
        .submissions[0]
    )
    assert set(row.parts.values()) == {"field_missing"}


def test_an_unknown_text_format_is_not_read() -> None:
    row = (
        plan_fetch(COURSE, [GOOD], {32: [submission(online_text=OnlineText("x", 4))]})
        .assignments[0]
        .submissions[0]
    )
    assert set(row.parts.values()) == {"text_format_not_read"}


def test_html_that_b15_does_not_define_is_not_read() -> None:
    text = OnlineText("<p>Report: R&amp;D</p>", 1)
    row = (
        plan_fetch(COURSE, [GOOD], {32: [submission(online_text=text)]})
        .assignments[0]
        .submissions[0]
    )
    assert set(row.parts.values()) == {"not_defined_character_reference"}


def test_the_assignments_to_read_are_the_graded_ones() -> None:
    plan = plan_fetch(COURSE, [GOOD, replace(GOOD, id=33, team_submission=True)], {})
    assert plan.assignment_ids_to_read() == [32]


def test_counts() -> None:
    rows = [submission(), submission(user_id=22, status="new")]
    plan = plan_fetch(
        COURSE, [GOOD, replace(GOOD, id=40, grading_type="scale")], {32: rows}
    )
    assert (plan.assignment_count, plan.to_grade_count, plan.submission_count) == (
        2,
        1,
        1,
    )


# --- the marking table (B1.3, EXT-09): read with the shared reader in libs/contracts ----------


def _status(assignment: Assignment) -> str:
    return plan_fetch(COURSE, [assignment], {}).assignments[0].status


def test_the_marking_table_is_read_with_its_criteria_and_points() -> None:
    [plan] = plan_fetch(COURSE, [GOOD], {}).assignments
    assert plan.status == "to_grade"
    assert plan.marking_table is not None
    assert (len(plan.marking_table.criteria), plan.marking_table.points_total) == (
        2,
        10,
    )
    assert plan.table_problem is None


def test_a_table_the_moodle_editor_wrapped_is_still_read() -> None:
    """The 5.3 editor adds tags inside cells; the shared reader keeps their text."""
    edited = TABLE_HTML.replace(
        "<td>Working demo</td>", "<td><p><strong>Working demo</strong></p></td>"
    )
    assert edited != TABLE_HTML
    [plan] = plan_fetch(COURSE, [replace(GOOD, description=edited)], {}).assignments
    assert plan.status == "to_grade"
    assert plan.marking_table is not None
    assert plan.marking_table.criteria[0].name == "Working demo"


def test_a_description_without_a_marking_table_is_skipped() -> None:
    no_table = replace(GOOD, description="<p>Build the app.</p>")
    [plan] = plan_fetch(COURSE, [no_table], {}).assignments
    assert (plan.status, plan.table_problem) == ("table_missing", None)
    assert plan.submissions == ()


def test_a_broken_marking_table_is_skipped_with_the_readers_reason() -> None:
    broken = TABLE_HTML.replace("<td>6</td>", "<td>six</td>")
    assert broken != TABLE_HTML
    [plan] = plan_fetch(COURSE, [replace(GOOD, description=broken)], {}).assignments
    assert plan.status == "table_invalid"
    assert plan.table_problem is not None
    assert (plan.table_problem.code, plan.table_problem.row) == ("bad_points", 1)
    assert (
        plan_fetch(COURSE, [replace(GOOD, description=broken)], {}).to_grade_count == 0
    )


def test_a_table_total_that_is_not_the_maximum_grade_is_skipped() -> None:
    """Design: the write refuses it (grade_scale_mismatch), so the fetch never offers it."""
    assert _status(replace(GOOD, max_grade=20)) == "grade_scale_mismatch"


def test_a_description_that_is_not_html_is_skipped() -> None:
    """Studio writes HTML (format 1); another format is not guessed at."""
    for format_ in (0, 2, 4, None):
        assert (
            _status(replace(GOOD, description_format=format_)) == "description_not_html"
        )


def test_the_table_is_read_only_after_the_cheaper_reasons() -> None:
    assert (
        _status(replace(GOOD, description="<p>none</p>", marking_workflow=False))
        == "workflow_off"
    )

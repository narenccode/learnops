"""B4 R16, R17 and R18 (contracts/moodle-ws.v1.md §3a; guide, #112, 26 Nov 2026): refused before
anything is sent.

R16 reads mod_assign_get_grades before the write and refuses a learner who already has a grade of 0
or more. R17 refuses a feedback comment when the assignment's comments are off. R18 refuses a course
or assignment in separate-groups mode. The fake follows the Moodle source and the shapes seen on the
5.3 lab (26 Nov and 7 Dec); separate-groups mode was never run on the lab.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from moodle_ws import (
    InvalidParameters,
    MoodleClient,
    MoodleUnreachable,
    Outcome,
    PermissionDenied,
    Site,
    SiteSettings,
    UnexpectedResponse,
    WriteContext,
    read_write_context,
    write_draft_grade,
)

from .conftest import VALID_WRITE
from .source_fake import ASSIGNMENT, COURSE, LEARNER, SourceFakeMoodle

SAVE = "mod_assign_save_grade"
STATUS = "mod_assign_get_submission_status"
GRADES = "mod_assign_get_grades"
CONTEXT = WriteContext(
    course_id=COURSE,
    assignment_id=ASSIGNMENT,
    comments_enabled=True,
    separate_groups=False,
)
COMMENT = {"assignfeedbackcomments_editor": {"text": "Good work", "format": 1}}


def client_for(moodle: SourceFakeMoodle, settings: SiteSettings) -> MoodleClient:
    return MoodleClient(
        replace(settings, site=Site.MOODLE53, moodle_version="5.3"), moodle
    )


def write(
    moodle: SourceFakeMoodle,
    settings: SiteSettings,
    context: Any = CONTEXT,
    **change: Any,
) -> Any:
    return write_draft_grade(
        client_for(moodle, settings), {**VALID_WRITE, **change}, 100, context
    )


def names(moodle: SourceFakeMoodle) -> list[str]:
    return [name for name, _ in moodle.calls]


# --- R16: read before write --------------------------------------------------------------------


def test_r16_the_grades_are_read_before_the_write(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    result = write(moodle, settings)
    assert result.outcome is Outcome.VERIFIED
    assert names(moodle) == [STATUS, GRADES, SAVE, STATUS, GRADES]


@pytest.mark.parametrize("stored", ["7.00000", "0.00000", "10"])
def test_r16_a_learner_with_a_grade_is_refused_and_nothing_is_sent(
    settings: SiteSettings, stored: str
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking", grade=stored)
    result = write(moodle, settings)
    assert result.outcome is Outcome.REFUSED_ALREADY_GRADED
    assert not result.write_sent
    assert moodle.count(SAVE) == 0
    assert moodle.grade == stored


@pytest.mark.parametrize("stored", [None, "", "  ", "-1.00000", "-1"])
def test_r16_every_form_of_no_grade_lets_the_write_go_ahead(
    settings: SiteSettings, stored: str | None
) -> None:
    """No row (warning 3), a cleared grade (empty), and a state with no grade (-1): lab, 26 Nov."""
    moodle = SourceFakeMoodle("5.3", state="inmarking", grade=stored)
    assert write(moodle, settings).outcome is Outcome.VERIFIED


def test_r16_a_null_grade_is_no_grade(settings: SiteSettings) -> None:
    row = {"userid": LEARNER, "attemptnumber": 0, "grade": None}
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    moodle.first_grades_answer = {
        "assignments": [{"assignmentid": ASSIGNMENT, "grades": [row]}],
        "warnings": [],
    }
    assert write(moodle, settings).outcome is Outcome.VERIFIED


def test_r16_another_learners_grade_does_not_count(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    moodle.other_rows = [
        {"userid": LEARNER + 1, "attemptnumber": 0, "grade": "9.00000"}
    ]
    assert write(moodle, settings).outcome is Outcome.VERIFIED


def test_r16_a_hidden_grade_on_an_earlier_attempt_is_never_replaced(
    settings: SiteSettings,
) -> None:
    """Review on #344: the mentor graded attempt 0 and allowed attempt 1, so get_grades returns no
    row for the learner. A draft for attempt 0 must not overwrite the mentor's 7."""
    moodle = SourceFakeMoodle(
        "5.3", state="inmarking", grade="7.00000", attempt=0, latest_attempt=1
    )
    result = write(moodle, settings, attemptnumber=0)
    assert result.outcome is Outcome.REFUSED_STATE_UNKNOWN
    assert not result.write_sent
    assert moodle.count(SAVE) == 0
    assert names(moodle) == [STATUS]  # refused before the R16 read
    assert moodle.grade == "7.00000"


def test_r16_a_write_to_an_attempt_after_the_latest_is_refused(
    settings: SiteSettings,
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    result = write(moodle, settings, attemptnumber=1)
    assert result.outcome is Outcome.REFUSED_STATE_UNKNOWN
    assert moodle.count(SAVE) == 0


def test_r16_the_latest_attempt_is_written(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking", latest_attempt=1)
    result = write(moodle, settings, attemptnumber=1)
    assert result.outcome is Outcome.VERIFIED
    assert moodle.attempt == 1


def test_r16_a_team_assignment_reads_the_team_submission(
    settings: SiteSettings,
) -> None:
    """A team assignment has `teamsubmission` and no `submission` (5.3 lab, 7 Dec 2026)."""
    moodle = SourceFakeMoodle("5.3", state="inmarking", team=True)
    assert write(moodle, settings).outcome is Outcome.VERIFIED


@pytest.mark.parametrize(
    "lastattempt",
    [
        {},  # neither submission nor teamsubmission
        {"submission": {}},
        {"submission": {"attemptnumber": -1}},
        {"submission": {"attemptnumber": "0"}},
        {"submission": {"attemptnumber": True}},
        {"submission": []},
        {"submission": {"attemptnumber": 0}, "teamsubmission": {"attemptnumber": 1}},
    ],
)
def test_r16_a_latest_attempt_that_cannot_be_read_refuses_the_write(
    settings: SiteSettings, lastattempt: dict[str, Any]
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    moodle.status_answer = {
        "lastattempt": {"gradingstatus": "inmarking", **lastattempt}
    }
    result = write(moodle, settings)
    assert result.outcome is Outcome.REFUSED_STATE_UNKNOWN
    assert moodle.count(SAVE) == 0


def _unreadable_grades() -> list[Any]:
    row = {"userid": LEARNER, "attemptnumber": 0, "grade": "seven"}
    entry = {"assignmentid": ASSIGNMENT, "grades": [row]}
    return [
        None,
        {"assignments": []},  # no warnings field
        {"assignments": [entry], "warnings": []},  # a grade that is not a number
        {
            "assignments": [],
            "warnings": [
                {"item": "assignment", "itemid": ASSIGNMENT, "warningcode": "1"}
            ],
        },
        {
            "assignments": [],
            "warnings": [{"item": "assignment", "itemid": 99, "warningcode": "3"}],
        },
        {
            "assignments": [{"assignmentid": ASSIGNMENT, "grades": []}] * 2,
            "warnings": [],
        },
        {"assignments": [{"assignmentid": ASSIGNMENT, "grades": {}}], "warnings": []},
        {
            "assignments": [
                {"assignmentid": ASSIGNMENT, "grades": [{"userid": "42", "grade": "1"}]}
            ],
            "warnings": [],
        },
    ]


@pytest.mark.parametrize("answer", _unreadable_grades())
def test_r16_grades_that_cannot_be_read_refuse_the_write(
    settings: SiteSettings, answer: Any
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    moodle.first_grades_answer = answer if answer is not None else []
    result = write(moodle, settings)
    assert result.outcome is Outcome.REFUSED_STATE_UNKNOWN
    assert moodle.count(SAVE) == 0


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        (MoodleUnreachable("x"), Outcome.REFUSED_STATE_UNKNOWN),
        (UnexpectedResponse("x"), Outcome.REFUSED_STATE_UNKNOWN),
        (PermissionDenied("x"), Outcome.ACCESS_DENIED),
    ],
)
def test_r16_a_failed_grades_read_sends_nothing(
    settings: SiteSettings, failure: Exception, outcome: Outcome
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking", failures={GRADES: failure})  # type: ignore[dict-item]
    assert write(moodle, settings).outcome is outcome
    assert moodle.count(SAVE) == 0


# --- R17: feedback comments off ----------------------------------------------------------------


def test_r17_a_comment_with_comments_off_is_refused_before_any_call(
    settings: SiteSettings,
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    off = replace(CONTEXT, comments_enabled=False)
    result = write(moodle, settings, off, plugindata=COMMENT)
    assert result.outcome is Outcome.REFUSED_COMMENTS_OFF
    assert moodle.calls == []


def test_r17_comments_off_without_a_comment_is_written(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    off = replace(CONTEXT, comments_enabled=False)
    assert write(moodle, settings, off).outcome is Outcome.VERIFIED


def test_r17_a_comment_with_comments_on_is_written(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    assert write(moodle, settings, plugindata=COMMENT).outcome is Outcome.VERIFIED


@pytest.mark.parametrize(
    "change",
    [
        # Review on #344: the transport sends a flat name as it is, and Moodle reads the comment.
        {"plugindata[assignfeedbackcomments_editor][text]": "Good work"},
        {"plugindata[assignfeedbackcomments_editor][format]": 1},
        {"plugindata": {"assignfeedbackcomments_editor[text]": "Good work"}},
        {"plugindata": [COMMENT]},
        {"plugindata": "Good work"},
    ],
)
@pytest.mark.parametrize("comments_enabled", [False, True])
def test_r17_flat_names_or_a_plugindata_that_is_not_a_mapping_are_refused(
    settings: SiteSettings, change: dict[str, Any], comments_enabled: bool
) -> None:
    """Refused whether comments are on or off: there is one way to give feedback, the mapping."""
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    context = replace(CONTEXT, comments_enabled=comments_enabled)
    with pytest.raises(InvalidParameters):
        write(moodle, settings, context, **change)
    assert moodle.calls == []


# --- R18: separate groups ----------------------------------------------------------------------


def test_r18_separate_groups_is_refused_before_any_call(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    result = write(moodle, settings, replace(CONTEXT, separate_groups=True))
    assert result.outcome is Outcome.REFUSED_GROUP_MODE
    assert moodle.calls == []


# --- the write context ------------------------------------------------------------------------


def test_the_context_reads_course_contents_and_assignment(
    settings: SiteSettings,
) -> None:
    moodle = SourceFakeMoodle("5.3")
    context = read_write_context(client_for(moodle, settings), COURSE, ASSIGNMENT)
    assert context == CONTEXT
    assert moodle.calls == [
        ("core_course_get_courses_by_field", {"field": "id", "value": COURSE}),
        ("core_course_get_contents", {"courseid": COURSE}),
        ("mod_assign_get_assignments", {"courseids": [COURSE]}),
    ]


@pytest.mark.parametrize(
    ("course", "module", "separate"),
    [
        (0, 0, False),
        (2, 0, False),
        (0, 2, False),
        (1, 0, True),
        (0, 1, True),
        (None, 0, True),
        (0, None, True),
        ("1", 0, True),
    ],
)
def test_the_context_marks_separate_groups_on_the_course_or_the_assignment(
    settings: SiteSettings, course: Any, module: Any, separate: bool
) -> None:
    """Mode 1 is separate groups, 2 visible groups. Missing or unreadable counts as separate."""
    moodle = SourceFakeMoodle("5.3", course_groupmode=course, module_groupmode=module)
    assert (
        read_write_context(
            client_for(moodle, settings), COURSE, ASSIGNMENT
        ).separate_groups
        is separate
    )


@pytest.mark.parametrize(
    ("value", "enabled"), [("1", True), ("0", False), (None, False), (1, False)]
)
def test_the_context_reads_whether_comments_are_on(
    settings: SiteSettings, value: Any, enabled: bool
) -> None:
    moodle = SourceFakeMoodle("5.3", comments_enabled=value)
    assert (
        read_write_context(
            client_for(moodle, settings), COURSE, ASSIGNMENT
        ).comments_enabled
        is enabled
    )


def test_an_assignment_not_in_the_course_is_unexpected(settings: SiteSettings) -> None:
    moodle = SourceFakeMoodle("5.3")
    with pytest.raises(UnexpectedResponse):
        read_write_context(client_for(moodle, settings), COURSE, 99)


@pytest.mark.parametrize(
    ("course", "assignment"), [(0, 7), (6, 0), (True, 7), (6, "7")]
)
def test_bad_ids_are_refused_before_reading(
    settings: SiteSettings, course: Any, assignment: Any
) -> None:
    moodle = SourceFakeMoodle("5.3")
    with pytest.raises(InvalidParameters):
        read_write_context(client_for(moodle, settings), course, assignment)
    assert moodle.calls == []


@pytest.mark.parametrize(
    "context", [None, "context", replace(CONTEXT, assignment_id=8)]
)
def test_a_missing_or_other_context_refuses_the_write(
    settings: SiteSettings, context: Any
) -> None:
    moodle = SourceFakeMoodle("5.3", state="inmarking")
    with pytest.raises(InvalidParameters):
        write(moodle, settings, context)
    assert moodle.calls == []

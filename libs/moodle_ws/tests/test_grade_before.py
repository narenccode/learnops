"""read_grade_before: the grade and marking state kept before a write (grading design §10.1 step 1).

The answers are fictional, in the shape grade_write already reads (`lastattempt.gradingstatus`;
`assignments[].grades[]`); no recorded data. Nothing here writes to Moodle.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from moodle_ws import (
    GradeBefore,
    InvalidParameters,
    MoodleClient,
    MoodleUnreachable,
    SiteSettings,
    read_grade_before,
)

ASSIGNMENT, LEARNER = 32, 21


class Scripted:
    def __init__(self, status: Any, grades: Any) -> None:
        self.answers = {
            "mod_assign_get_submission_status": status,
            "mod_assign_get_grades": grades,
        }
        self.functions: list[str] = []

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        self.functions.append(function)
        answer = self.answers[function]
        if isinstance(answer, Exception):
            raise answer
        return answer


def status(state: str = "inmarking") -> dict[str, Any]:
    return {"lastattempt": {"gradingstatus": state}}


def grades(*rows: dict[str, Any], warnings: list[Any] | None = None) -> dict[str, Any]:
    return {
        "assignments": [{"assignmentid": ASSIGNMENT, "grades": list(rows)}],
        "warnings": [] if warnings is None else warnings,
    }


def read(settings: SiteSettings, moodle: Scripted) -> GradeBefore:
    return read_grade_before(MoodleClient(settings, moodle), ASSIGNMENT, LEARNER)


def test_a_stored_grade_and_the_state_are_read(settings: SiteSettings) -> None:
    moodle = Scripted(
        status(), grades({"userid": LEARNER, "grade": "7.50000", "attemptnumber": 0})
    )
    assert read(settings, moodle) == GradeBefore("7.50000", True, "inmarking")
    assert "mod_assign_save_grade" not in moodle.functions  # read only


@pytest.mark.parametrize("value", [None, "", "-1.00000"])
def test_no_grade_is_none_but_read(settings: SiteSettings, value: Any) -> None:
    moodle = Scripted(status("notmarked"), grades({"userid": LEARNER, "grade": value}))
    assert read(settings, moodle) == GradeBefore(None, True, "notmarked")


def test_another_learners_grade_is_not_this_learners(settings: SiteSettings) -> None:
    moodle = Scripted(status(), grades({"userid": 99, "grade": "9.00000"}))
    assert read(settings, moodle) == GradeBefore(None, True, "inmarking")


def test_grades_that_cannot_be_read_are_unknown_not_no_grade(
    settings: SiteSettings,
) -> None:
    unreadable = grades(warnings=[{"warningcode": "1", "itemid": ASSIGNMENT}])
    assert read(settings, Scripted(status(), unreadable)) == GradeBefore(
        None, False, "inmarking"
    )
    failing = Scripted(status(), MoodleUnreachable("did not answer"))
    assert read(settings, failing) == GradeBefore(None, False, "inmarking")


def test_a_state_that_cannot_be_read_is_none(settings: SiteSettings) -> None:
    moodle = Scripted(MoodleUnreachable("did not answer"), grades())
    assert read(settings, moodle) == GradeBefore(None, True, None)


def test_bad_ids_are_refused_before_any_call(settings: SiteSettings) -> None:
    moodle = Scripted(status(), grades())
    with pytest.raises(InvalidParameters):
        read_grade_before(MoodleClient(settings, moodle), 0, LEARNER)
    assert moodle.functions == []

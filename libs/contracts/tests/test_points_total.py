"""The points total of a course (PRD B1.2 rule 3): the points of its assignments add up to
`course.total_points` (default 100).

The rule is a function for callers that need it (Studio's build, FR-S-06); `validate_package` and
`validate_course_document` do not call it, so B8.3's CK-03 variant (`total_points: 120`) stays a
valid B1 package and keeps `points_total_not_checked` in its report. Peer decision on #393.
"""

from __future__ import annotations

import pytest

from contracts import validate_course_document
from contracts.course_rules import check_points_total

from .helpers import Doc, not_checked_codes


def tasks(doc: Doc) -> list[Doc]:
    return [
        a for s in doc["sections"] for a in s["activities"] if a["type"] == "assignment"
    ]


def test_the_example_course_adds_up(example_doc: Doc) -> None:
    assert check_points_total(example_doc) == []


def test_a_total_that_differs_from_the_sum_is_reported(example_doc: Doc) -> None:
    example_doc["course"]["total_points"] = 120
    (issue,) = check_points_total(example_doc)
    assert (issue.code, issue.rule) == ("points_total_mismatch", "B1.2 rule 3")
    assert issue.location == ("course", "total_points")
    assert "100" in issue.message and "120" in issue.message
    assert "total_points" in issue.fix_hint


def test_an_absent_total_means_100(example_doc: Doc) -> None:
    del example_doc["course"]["total_points"]
    assert check_points_total(example_doc) == []
    tasks(example_doc)[0]["points"] = 40  # 40 + 50 = 90, not 100
    (issue,) = check_points_total(example_doc)
    assert issue.code == "points_total_mismatch"
    assert "90" in issue.message and "100" in issue.message


def test_only_assignments_count(example_doc: Doc) -> None:
    # A guide page carrying `points` is not graded: the sum stays 100.
    example_doc["sections"][0]["activities"][0]["points"] = 7
    assert check_points_total(example_doc) == []


def test_an_assignment_without_points_counts_as_zero(example_doc: Doc) -> None:
    del tasks(example_doc)[1]["points"]
    (issue,) = check_points_total(example_doc)
    assert "50" in issue.message and "100" in issue.message


def test_the_sum_is_exact(example_doc: Doc) -> None:
    example_doc["course"]["total_points"] = 10**18 + 1
    tasks(example_doc)[0]["points"] = 10**18
    tasks(example_doc)[1]["points"] = 1
    assert check_points_total(example_doc) == []


@pytest.mark.parametrize("total", [0, 99, 101, 120])
def test_every_other_total_is_reported(example_doc: Doc, total: int) -> None:
    example_doc["course"]["total_points"] = total
    assert [i.code for i in check_points_total(example_doc)] == [
        "points_total_mismatch"
    ]


def test_the_validator_does_not_call_it(example_doc: Doc) -> None:
    """A course whose points do not add up is still a valid B1 document, and the report still
    says that rule 3 was not checked (B8.3's CK-03 variant depends on both)."""
    example_doc["course"]["total_points"] = 120
    report = validate_course_document(example_doc)
    assert report.ok, [e.message for e in report.errors]
    assert "points_total_not_checked" in not_checked_codes(report)

"""One guide Page and one task Assignment in each week (PRD B1.2 rule 1), in both modes.

Where the unlock rule (rule 2) already reports a week's number of assignments, rule 1 stays quiet
about it, so one mistake gives one error.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from contracts import DirectorySource, validate_course_document, validate_package

from .helpers import (
    ROOT,
    WEEK1,
    WEEK2,
    Doc,
    error_codes,
    not_checked_codes,
    only,
    to_sections_only,
)


def add(doc: Doc, week: int, kind: str, idnumber: str) -> None:
    """Add a copy of the week's guide (for a page) or task (for an assignment)."""
    source = doc["sections"][week]["activities"][0 if kind == "page" else 1]
    extra = copy.deepcopy(source)
    extra["idnumber"] = idnumber
    doc["sections"][week]["activities"].append(extra)


@pytest.mark.parametrize(
    ("week", "place"), [(0, WEEK1), (1, WEEK2)], ids=["first", "last"]
)
def test_a_week_without_a_guide_page_is_reported(
    example_doc: Doc, week: int, place: tuple[str | int, ...]
) -> None:
    del example_doc["sections"][week]["activities"][0]
    issue = only(validate_course_document(example_doc).errors)
    assert (issue.code, issue.rule) == ("week_page_count", "B1.2 rule 1")
    assert issue.location == place + ("activities",)
    assert "0 pages" in issue.message and issue.fix_hint


def test_a_week_with_two_pages_is_reported(example_doc: Doc) -> None:
    add(example_doc, 0, "page", "wk-01-more")
    issue = only(validate_course_document(example_doc).errors)
    assert issue.code == "week_page_count" and "2 pages" in issue.message


def test_the_last_week_without_a_task_is_reported(example_doc: Doc) -> None:
    del example_doc["sections"][1]["activities"][1]
    issue = only(validate_course_document(example_doc).errors)
    assert (issue.code, issue.rule) == ("week_task_count", "B1.2 rule 1")
    assert issue.location == WEEK2 + ("activities",)
    assert "0 assignments" in issue.message


def test_an_earlier_week_with_two_tasks_gives_one_error(example_doc: Doc) -> None:
    add(example_doc, 0, "assignment", "wk-01-extra")
    assert error_codes(validate_course_document(example_doc)) == [
        "unlock_previous_task_count"
    ]


@pytest.mark.parametrize("week", [0, 1])
def test_sections_only_counts_every_listed_week(example_doc: Doc, week: int) -> None:
    to_sections_only(example_doc)
    add(example_doc, week, "assignment", "wk-extra-task")
    assert error_codes(validate_course_document(example_doc)) == ["week_task_count"]


def test_url_and_label_extras_are_allowed(example_doc: Doc) -> None:
    example_doc["sections"][0]["activities"] += [
        {"type": "url", "idnumber": "wk-01-link", "title": "A link"},
        {"type": "label", "idnumber": "wk-01-note", "title": "A note"},
    ]
    report = validate_course_document(example_doc)
    assert report.errors == ()
    assert "week_structure_not_checked" not in not_checked_codes(report)


PACKAGES = sorted(
    folder
    for folder in (
        ROOT / "testdata" / "b8-2-sample-course" / "package",
        *(ROOT / "testdata" / "b8-3-planted-errors").glob("*/package"),
    )
)


@pytest.mark.parametrize("folder", PACKAGES, ids=lambda p: p.parent.name)
def test_the_sample_and_planted_packages_keep_their_weeks(folder: Path) -> None:
    """The checker's builder refuses a package with B1 errors, so these must not gain one."""
    report = validate_package(DirectorySource(folder))
    assert not {i.code for i in report.errors} & {"week_page_count", "week_task_count"}

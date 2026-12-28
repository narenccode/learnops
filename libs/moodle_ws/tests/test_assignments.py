"""Typed reads of assignments and submissions (design §4.1 normalized models; FR-G-01 support).

The answers are fictional, written in the shape that mod_assign_get_assignments and
mod_assign_get_submissions returned on the Moodle 5.3 lab on 7 December 2026 (fields and nesting
only; no recorded data). Anything that does not fit that shape is refused, never returned in part.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from moodle_ws import (
    Assignment,
    InvalidParameters,
    MoodleClient,
    SiteSettings,
    Submission,
    UnexpectedResponse,
    get_assignments,
    get_submissions,
)

from .conftest import FAKE_URL
from .fake_transport import FakeTransport

COURSE = 6


def config(
    plugin: str, enabled: str = "1", subtype: str = "assignsubmission"
) -> dict[str, str]:
    return {"plugin": plugin, "subtype": subtype, "name": "enabled", "value": enabled}


def assignment_row(**change: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": 32,
        "cmid": 84,
        "course": COURSE,
        "name": "Week 2 project",
        "intro": '<table data-marking-table="v1"></table>',
        "introformat": 1,
        "grade": 10,
        "markingworkflow": 1,
        "teamsubmission": 0,
        "configs": [
            config("onlinetext"),
            {
                "plugin": "onlinetext",
                "subtype": "assignsubmission",
                "name": "wordlimit",
                "value": "0",
            },
            config("file", "0"),
            config("comments", subtype="assignfeedback"),
        ],
        "duedate": 1796149800,  # an unknown field is ignored
    }
    return row | change


def assignments_answer(*rows: Any) -> dict[str, Any]:
    course = {
        "id": COURSE,
        "shortname": "DEMO",
        "fullname": "Demo",
        "assignments": list(rows),
    }
    return {"courses": [course], "warnings": []}


def file_entry(**change: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "filename": "report.md",
        "filepath": "/",
        "filesize": 66,
        "mimetype": "text/markdown",
        "isexternalfile": False,
        "fileurl": f"{FAKE_URL}/webservice/pluginfile.php/90/assignsubmission_file/submission_files/32/report.md",
    }
    return entry | change


def submission_row(**change: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": 32,
        "userid": 21,
        "attemptnumber": 0,
        "status": "submitted",
        "groupid": 0,
        "timemodified": 1795610928,
        "gradingstatus": "notgraded",
        "plugins": [
            {
                "type": "onlinetext",
                "name": "Online text",
                "editorfields": [
                    {"name": "onlinetext", "text": "<p>Repository: r</p>", "format": 1}
                ],
                "fileareas": [{"area": "submissions_onlinetext", "files": []}],
            },
            {
                "type": "file",
                "name": "File submissions",
                "fileareas": [{"area": "submission_files", "files": [file_entry()]}],
            },
            {"type": "comments", "name": "Submission comments"},
        ],
    }
    return row | change


def submissions_answer(*rows: Any, assignment_id: int = 32) -> dict[str, Any]:
    return {
        "assignments": [{"assignmentid": assignment_id, "submissions": list(rows)}],
        "warnings": [],
    }


def client(settings: SiteSettings, answer: Any) -> tuple[MoodleClient, FakeTransport]:
    transport = FakeTransport(answer=answer)
    return MoodleClient(settings, transport), transport


# --- assignments --------------------------------------------------------------------------------


def test_an_assignment_is_read_into_its_model(settings: SiteSettings) -> None:
    moodle, transport = client(settings, assignments_answer(assignment_row()))
    assert get_assignments(moodle, COURSE) == [
        Assignment(
            id=32,
            cmid=84,
            course_id=COURSE,
            name="Week 2 project",
            description='<table data-marking-table="v1"></table>',
            description_format=1,
            max_grade=10,
            grading_type="points",
            marking_workflow=True,
            team_submission=False,
            submission_types=frozenset({"onlinetext"}),
        )
    ]
    assert transport.calls == [("mod_assign_get_assignments", {"courseids": [COURSE]})]


@pytest.mark.parametrize(
    ("grade", "kind"), [(10, "points"), (-3, "scale"), (0, "none")]
)
def test_the_grading_type_comes_from_the_sign_of_grade(
    settings: SiteSettings, grade: int, kind: str
) -> None:
    moodle, _ = client(settings, assignments_answer(assignment_row(grade=grade)))
    assert get_assignments(moodle, COURSE)[0].grading_type == kind


def test_workflow_off_and_team_submission_are_reported(settings: SiteSettings) -> None:
    moodle, _ = client(
        settings,
        assignments_answer(assignment_row(markingworkflow=0, teamsubmission=1)),
    )
    found = get_assignments(moodle, COURSE)[0]
    assert (found.marking_workflow, found.team_submission) == (False, True)


@pytest.mark.parametrize(
    ("value", "read"), [(0, 0), (1, 1), (True, None), ("0", None), (None, None)]
)
def test_marking_allocation_is_read_only_as_a_whole_number(
    settings: SiteSettings, value: Any, read: int | None
) -> None:
    # Grading writes only when it is 0 (design §10.1, precondition 12): anything else is None.
    moodle, _ = client(
        settings, assignments_answer(assignment_row(markingallocation=value))
    )
    assert get_assignments(moodle, COURSE)[0].marking_allocation == read


def test_marking_allocation_left_out_is_none(settings: SiteSettings) -> None:
    moodle, _ = client(settings, assignments_answer(assignment_row()))
    assert get_assignments(moodle, COURSE)[0].marking_allocation is None


def test_a_course_with_no_assignments_is_an_empty_list(settings: SiteSettings) -> None:
    moodle, _ = client(settings, assignments_answer())
    assert get_assignments(moodle, COURSE) == []


@pytest.mark.parametrize("course_id", [0, -1, True, "6", 6.0, None])
def test_a_bad_course_id_is_refused_before_sending(
    settings: SiteSettings, course_id: Any
) -> None:
    moodle, transport = client(settings, assignments_answer())
    with pytest.raises(InvalidParameters):
        get_assignments(moodle, course_id)
    assert transport.calls == []


def _broken_assignments() -> list[Any]:
    good = assignments_answer(assignment_row())
    cases: list[Any] = [
        None,
        [],
        {"courses": []},
        {"courses": [], "warnings": [{"warningcode": "1"}]},
    ]
    other_course = copy.deepcopy(good)
    other_course["courses"][0]["id"] = 7
    two_courses = copy.deepcopy(good)
    two_courses["courses"].append(copy.deepcopy(good["courses"][0]))
    cases += [other_course, two_courses]
    changes: list[tuple[str, Any]] = [
        ("id", "32"),
        ("cmid", None),
        ("course", 7),
        ("name", 5),
        ("intro", None),
        ("grade", 1.5),
        ("markingworkflow", 2),
        ("teamsubmission", True),
        ("configs", {}),
    ]
    for key, value in changes:
        cases.append(assignments_answer(assignment_row(**{key: value})))
    no_cmid = assignment_row()
    del no_cmid["cmid"]
    cases.append(assignments_answer(no_cmid))
    cases.append(assignments_answer(assignment_row(configs=[{"plugin": "file"}])))
    return cases


@pytest.mark.parametrize("answer", _broken_assignments())
def test_an_assignments_answer_that_does_not_fit_is_refused(
    settings: SiteSettings, answer: Any
) -> None:
    moodle, _ = client(settings, answer)
    with pytest.raises(UnexpectedResponse):
        get_assignments(moodle, COURSE)


# --- submissions -------------------------------------------------------------------------------


def test_a_submission_is_read_with_its_text_and_file(settings: SiteSettings) -> None:
    moodle, transport = client(settings, submissions_answer(submission_row()))
    found = get_submissions(moodle, [32])
    assert list(found) == [32]
    submission = found[32][0]
    assert isinstance(submission, Submission)
    assert (submission.user_id, submission.attempt_number, submission.status) == (
        21,
        0,
        "submitted",
    )
    assert (
        submission.group_id,
        submission.time_modified,
        submission.grading_status,
    ) == (0, 1795610928, "notgraded")
    assert submission.online_text is not None
    assert (submission.online_text.text, submission.online_text.format) == (
        "<p>Repository: r</p>",
        1,
    )
    [stored] = submission.files
    assert (stored.name, stored.size, stored.mimetype) == (
        "report.md",
        66,
        "text/markdown",
    )
    # C-08: only the path from the site address, never the host
    assert (
        stored.path
        == "webservice/pluginfile.php/90/assignsubmission_file/submission_files/32/report.md"
    )
    assert transport.calls == [("mod_assign_get_submissions", {"assignmentids": [32]})]


def test_a_new_row_has_no_text_and_no_files(settings: SiteSettings) -> None:
    row = submission_row(
        status="new",
        plugins=[
            {
                "type": "onlinetext",
                "name": "Online text",
                "editorfields": [],
                "fileareas": [],
            }
        ],
    )
    moodle, _ = client(settings, submissions_answer(row))
    submission = get_submissions(moodle, [32])[32][0]
    assert (submission.online_text, submission.files) == (None, ())


def test_an_assignment_with_no_rows_is_an_empty_list(settings: SiteSettings) -> None:
    moodle, _ = client(settings, submissions_answer())
    assert get_submissions(moodle, [32]) == {32: []}


def test_a_site_under_a_folder_keeps_the_path_after_it(settings: SiteSettings) -> None:
    from dataclasses import replace

    folder = replace(settings, url=FAKE_URL + "/moodle")
    entry = file_entry(
        fileurl=f"{FAKE_URL}/moodle/webservice/pluginfile.php/1/a/b/2/report.md"
    )
    moodle, _ = client(
        folder,
        submissions_answer(
            submission_row(
                plugins=[
                    {
                        "type": "file",
                        "fileareas": [{"area": "submission_files", "files": [entry]}],
                    }
                ]
            )
        ),
    )
    assert (
        get_submissions(moodle, [32])[32][0].files[0].path
        == "webservice/pluginfile.php/1/a/b/2/report.md"
    )


@pytest.mark.parametrize("ids", [[], [0], [True], ["32"], [32, 32], None, 32])
def test_bad_assignment_ids_are_refused_before_sending(
    settings: SiteSettings, ids: Any
) -> None:
    moodle, transport = client(settings, submissions_answer())
    with pytest.raises(InvalidParameters):
        get_submissions(moodle, ids)
    assert transport.calls == []


def _files(*entries: Any) -> dict[str, Any]:
    return submissions_answer(
        submission_row(
            plugins=[
                {
                    "type": "file",
                    "fileareas": [{"area": "submission_files", "files": list(entries)}],
                }
            ]
        )
    )


def _broken_submissions() -> list[Any]:
    cases: list[Any] = [
        None,
        {"assignments": []},
        {"assignments": [], "warnings": [{"warningcode": "3"}]},
        submissions_answer(assignment_id=33),  # not the assignment asked for
        {"assignments": [{"assignmentid": 32, "submissions": []}] * 2, "warnings": []},
        {"assignments": [{"assignmentid": 32}], "warnings": []},
    ]
    for key, value in [
        ("userid", "21"),
        ("attemptnumber", -1),
        ("status", None),
        ("groupid", None),
        ("timemodified", "now"),
        ("gradingstatus", 1),
        ("plugins", {}),
    ]:
        cases.append(submissions_answer(submission_row(**{key: value})))
    cases.append(
        submissions_answer(
            submission_row(
                plugins=[
                    {
                        "type": "onlinetext",
                        "editorfields": [
                            {"name": "onlinetext", "text": 5, "format": 1}
                        ],
                    }
                ]
            )
        )
    )
    cases += [
        _files(
            file_entry(
                fileurl="https://elsewhere.invalid/webservice/pluginfile.php/1/x"
            )
        ),
        _files(
            file_entry(
                fileurl="http://moodle45.lab.invalid/webservice/pluginfile.php/1/x"
            )
        ),
        _files(file_entry(fileurl=FAKE_URL + "/../x")),
        _files(file_entry(filesize="66")),
        _files(file_entry(filename=None)),
    ]
    return cases


@pytest.mark.parametrize("answer", _broken_submissions())
def test_a_submissions_answer_that_does_not_fit_is_refused(
    settings: SiteSettings, answer: Any
) -> None:
    moodle, _ = client(settings, answer)
    with pytest.raises(UnexpectedResponse):
        get_submissions(moodle, [32])


def test_an_external_file_is_kept_without_a_path(settings: SiteSettings) -> None:
    entry = file_entry(isexternalfile=True, fileurl="https://elsewhere.invalid/x")
    moodle, _ = client(settings, _files(entry))
    stored = get_submissions(moodle, [32])[32][0].files[0]
    assert (stored.external, stored.path) == (True, None)


# --- review on #318: what Moodle's source returns (MOODLE_503_STABLE, mod/assign/externallib.php) --


def no_submissions_warning(assignment_id: int = 32) -> dict[str, Any]:
    return {
        "item": "assignment",
        "itemid": assignment_id,
        "warningcode": "3",
        "message": "No submissions found",
    }


def test_no_submissions_comes_with_warning_3_and_is_an_empty_list(
    settings: SiteSettings,
) -> None:
    answer = submissions_answer()
    answer["warnings"] = [no_submissions_warning()]
    moodle, _ = client(settings, answer)
    assert get_submissions(moodle, [32]) == {32: []}


def test_warning_3_for_one_assignment_does_not_block_the_others(
    settings: SiteSettings,
) -> None:
    answer = {
        "assignments": [
            {"assignmentid": 32, "submissions": [submission_row()]},
            {"assignmentid": 33, "submissions": []},
        ],
        "warnings": [no_submissions_warning(33)],
    }
    moodle, _ = client(settings, answer)
    found = get_submissions(moodle, [32, 33])
    assert (len(found[32]), found[33]) == (1, [])


@pytest.mark.parametrize(
    "warning",
    [
        no_submissions_warning(99),  # not an assignment asked for
        {**no_submissions_warning(), "warningcode": "1"},  # the account may not view it
        {**no_submissions_warning(), "itemid": "32"},
        {"warningcode": "3"},
    ],
)
def test_any_other_warning_still_refuses_the_read(
    settings: SiteSettings, warning: Any
) -> None:
    answer = submissions_answer()
    answer["warnings"] = [warning]
    moodle, _ = client(settings, answer)
    with pytest.raises(UnexpectedResponse):
        get_submissions(moodle, [32])


def test_warning_3_with_rows_is_refused(settings: SiteSettings) -> None:
    answer = submissions_answer(submission_row())
    answer["warnings"] = [no_submissions_warning()]
    moodle, _ = client(settings, answer)
    with pytest.raises(UnexpectedResponse):
        get_submissions(moodle, [32])


def test_a_hidden_description_is_none_and_does_not_block_the_course(
    settings: SiteSettings,
) -> None:
    hidden = assignment_row(id=33, cmid=85)
    del hidden["intro"], hidden["introformat"]
    moodle, _ = client(settings, assignments_answer(assignment_row(), hidden))
    found = get_assignments(moodle, COURSE)
    assert found[0].description is not None
    assert (found[1].description, found[1].description_format) == (None, None)


@pytest.mark.parametrize("missing", ["intro", "introformat"])
def test_half_a_description_is_refused(settings: SiteSettings, missing: str) -> None:
    row = assignment_row()
    del row[missing]
    moodle, _ = client(settings, assignments_answer(row))
    with pytest.raises(UnexpectedResponse):
        get_assignments(moodle, COURSE)


def test_a_course_id_that_is_not_a_whole_number_is_refused(
    settings: SiteSettings,
) -> None:
    moodle, _ = client(settings, assignments_answer(assignment_row(course=6.0)))
    with pytest.raises(UnexpectedResponse):
        get_assignments(moodle, COURSE)


@pytest.mark.parametrize(
    "path",
    [
        "/webservice/pluginfile.php/1/a/%2e%2e/%2e%2e/x",
        "/webservice/pluginfile.php/1/a%2f..%2fx",
        "/webservice/pluginfile.php/1/%2E/x",
        "/webservice/pluginfile.php/1/a%2Fb",
    ],
)
def test_encoded_dot_and_slash_parts_are_refused(
    settings: SiteSettings, path: str
) -> None:
    moodle, _ = client(settings, _files(file_entry(fileurl=FAKE_URL + path)))
    with pytest.raises(UnexpectedResponse):
        get_submissions(moodle, [32])


@pytest.mark.parametrize(
    "fileurl", ["http://[bad", "https://moodle45.lab.invalid:99999/x"]
)
def test_a_malformed_file_address_is_unexpected_not_a_crash(
    settings: SiteSettings, fileurl: str
) -> None:
    moodle, _ = client(settings, _files(file_entry(fileurl=fileurl)))
    with pytest.raises(UnexpectedResponse):
        get_submissions(moodle, [32])

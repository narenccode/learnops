"""The saved assignment list and the mentor's confirmation against PostgreSQL 16 (FR-G-01; design
§4.1, §6.1; Q71; PRD OPS-06).

`remember_assignments` (the fetch) and `PostgresAssignments` (the routes) on the migrated throwaway
database. Skipped without TEST_DATABASE_URL. Test data only.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from test_web_course_access import LINK, MENTOR
from test_write_job_postgres import URL, migrated

from contracts import Criterion, MarkingTable
from grading.fetch import AssignmentPlan
from grading.jobs.fetch_job import remember_assignments
from grading.web.assignment_route import AssignmentsDown, PostgresAssignments
from grading.web.course_access import CourseAccess

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
ACCESS = CourseAccess(MENTOR, LINK)  # moodle53, course 6
TABLE = MarkingTable(
    "table",
    (
        Criterion("Working demo", 6, "It opens.", ()),
        Criterion("Report", 4, "Two choices.", ()),
    ),
    10,
)


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    yield from migrated()


@pytest.fixture(autouse=True)
def empty(database: Any) -> None:
    database.execute("DELETE FROM grading.assignment_key")
    database.execute("DELETE FROM grading.course_assignment")


def plan(
    cmid: int, name: str = "Week project", status: Any = "to_grade"
) -> AssignmentPlan:
    table = TABLE if status == "to_grade" else None
    return AssignmentPlan(cmid + 1000, cmid, name, 10, status, table, None, ())


def store(url: str = URL) -> PostgresAssignments:
    return PostgresAssignments(url, 5.0)


def audit_rows(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT actor, object_ids FROM shared.audit_log WHERE action = 'assignment.confirm' "
        "ORDER BY id"
    ).fetchall()


def pairs(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT cmid, b1_idnumber, confirmed_by FROM grading.assignment_key ORDER BY cmid"
    ).fetchall()


# --- the saved list (the fetch) ------------------------------------------------------------------


def test_a_fetch_saves_every_assignment_it_saw_confirmed_or_not(database: Any) -> None:
    remember_assignments(
        database,
        "moodle53",
        6,
        [plan(84, "Week 2 project"), plan(86, "Team task", "team_submission")],
    )
    rows = database.execute(
        "SELECT cmid, name, status, max_grade, criteria FROM grading.course_assignment "
        "ORDER BY cmid"
    ).fetchall()
    assert rows == [
        (84, "Week 2 project", "to_grade", 10, 2),
        (86, "Team task", "team_submission", 10, None),
    ]


def test_the_next_fetch_replaces_the_list_and_keeps_the_confirmations(
    database: Any,
) -> None:
    remember_assignments(database, "moodle53", 6, [plan(84), plan(85)])
    assert store().confirm(ACCESS, 84, "week-2-project") == "confirmed"
    remember_assignments(
        database, "moodle53", 6, [plan(84, "Week 2 (renamed)"), plan(87)]
    )
    listed = store().list(ACCESS)
    assert [(a.cmid, a.name) for a in listed] == [
        (84, "Week 2 (renamed)"),
        (87, "Week project"),
    ]
    assert listed[0].b1_idnumber == "week-2-project"
    # The removed assignment left the list; the confirmation stays where it is.
    assert pairs(database) == [(84, "week-2-project", "mentor-sub-1")]


def test_another_course_is_never_touched_or_listed(database: Any) -> None:
    remember_assignments(database, "moodle53", 7, [plan(90)])
    remember_assignments(database, "moodle53", 6, [plan(84)])
    remember_assignments(database, "moodle53", 6, [])
    assert store().list(ACCESS) == []
    assert database.execute(
        "SELECT cmid FROM grading.course_assignment"
    ).fetchall() == [(90,)]


def test_a_name_longer_than_moodles_field_is_cut_not_refused(database: Any) -> None:
    remember_assignments(database, "moodle53", 6, [plan(84, "n" * 300)])
    (row,) = store().list(ACCESS)
    assert len(row.name) == 255


# --- the confirmation (the route) ----------------------------------------------------------------


def test_a_confirmation_stores_the_pair_and_its_audit_entry(database: Any) -> None:
    remember_assignments(database, "moodle53", 6, [plan(85)])
    before = len(audit_rows(database))
    assert store().confirm(ACCESS, 85, "week-3-project") == "confirmed"
    assert pairs(database) == [(85, "week-3-project", "mentor-sub-1")]
    rows = audit_rows(database)
    assert len(rows) == before + 1
    assert rows[-1] == (
        "mentor-sub-1",
        {"site": "moodle53", "course": 6, "cmid": 85, "b1_idnumber": "week-3-project"},
    )
    (listed,) = store().list(ACCESS)
    assert listed.b1_idnumber == "week-3-project" and listed.confirmed_at is not None


def test_a_confirmation_is_made_once(database: Any) -> None:
    remember_assignments(database, "moodle53", 6, [plan(85)])
    assert store().confirm(ACCESS, 85, "week-3-project") == "confirmed"
    before = len(audit_rows(database))
    assert store().confirm(ACCESS, 85, "week-4-project") == "already_confirmed"
    assert pairs(database) == [(85, "week-3-project", "mentor-sub-1")]
    assert len(audit_rows(database)) == before


def test_one_b1_assignment_is_never_two_moodle_assignments(database: Any) -> None:
    remember_assignments(database, "moodle53", 6, [plan(84), plan(85)])
    assert store().confirm(ACCESS, 84, "week-2-project") == "confirmed"
    assert store().confirm(ACCESS, 85, "week-2-project") == "idnumber_taken"
    assert pairs(database) == [(84, "week-2-project", "mentor-sub-1")]


def test_an_assignment_the_fetch_has_not_seen_is_not_found(database: Any) -> None:
    remember_assignments(
        database, "moodle53", 7, [plan(85)]
    )  # another course's assignment
    assert store().confirm(ACCESS, 85, "week-3-project") == "not_found"
    assert pairs(database) == []


def test_without_its_audit_entry_nothing_is_confirmed(database: Any) -> None:
    remember_assignments(database, "moodle53", 6, [plan(85)])
    database.execute(
        "CREATE FUNCTION shared.refuse_confirm_audit() RETURNS trigger LANGUAGE plpgsql AS "
        "$$BEGIN RAISE EXCEPTION 'audit refused'; END$$"
    )
    database.execute(
        "CREATE TRIGGER refuse_confirm_audit BEFORE INSERT ON shared.audit_log "
        "FOR EACH ROW EXECUTE FUNCTION shared.refuse_confirm_audit()"
    )
    try:
        with pytest.raises(AssignmentsDown):
            store().confirm(ACCESS, 85, "week-3-project")
    finally:
        database.execute("DROP TRIGGER refuse_confirm_audit ON shared.audit_log")
        database.execute("DROP FUNCTION shared.refuse_confirm_audit()")
    assert pairs(database) == []


def test_a_database_that_does_not_answer_is_assignments_down() -> None:
    unreachable = PostgresAssignments("postgresql://nobody:x@127.0.0.1:1/none", 2.0)
    with pytest.raises(AssignmentsDown):
        unreachable.list(ACCESS)
    with pytest.raises(AssignmentsDown):
        unreachable.confirm(ACCESS, 85, "week-3-project")

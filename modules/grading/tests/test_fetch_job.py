"""The fetch job without a database (FR-G-01; design §5.2, §5.4; §13 row 15; T20 fetch with faults).

The scripted fake Moodle of test_fetch_cli.py answers by function name; a tiny fake connection
answers the one query asked before Moodle is read. Test data only.
"""

from __future__ import annotations

import threading
import uuid
from contextlib import nullcontext
from typing import Any

import pytest
from test_fetch_cli import ENV, FakeMoodle

from contracts import Check, Criterion, MarkingTable
from grading.jobs.fetch_job import fetch_handler, table_hash, table_json, version_key
from grading.jobs.queue import Job
from grading.jobs.runner import Failed, JobContext, Retry
from moodle_ws import MoodleUnreachable, PermissionDenied, TokenInvalid
from moodle_ws.assignments import Submission


def job(site: str = "moodle53") -> Job:
    return Job(
        uuid.uuid4(),
        uuid.uuid4(),
        "fetch",
        site,
        6,
        None,
        {},
        "running",
        1,
        5,
        "w",
        None,
    )


class NoKeys:
    """A connection with no confirmed assignment; it records that it was closed."""

    def __init__(self) -> None:
        self.closed = False

    def execute(self, query: str, params: Any = None) -> Any:
        assert "assignment_key" in query

        class Rows:
            def fetchall(self) -> list[Any]:
                return []

        return Rows()

    def transaction(self) -> Any:
        return nullcontext()

    def close(self) -> None:
        self.closed = True


def handle(
    moodle: FakeMoodle, database: Any = None, the_job: Job | None = None
) -> None:
    connection = database if database is not None else NoKeys()
    handler = fetch_handler(lambda: connection, lambda: moodle, ENV)
    handler(JobContext(the_job or job(), threading.Event()))


# --- what is stored, and how it is keyed --------------------------------------------------------


def table(*checks: Check) -> MarkingTable:
    return MarkingTable(
        "table",
        (
            Criterion("Working demo", 6, "The demo link opens the app.", checks),
            Criterion("Report", 4, "The report explains two choices.", ()),
        ),
        10,
    )


def test_the_stored_table_holds_criteria_points_text_and_checks() -> None:
    stored = table_json(table(Check("http_ok", None)))
    assert stored == {
        "points_total": 10,
        "criteria": [
            {
                "name": "Working demo",
                "points": 6,
                "full_marks_when": "The demo link opens the app.",
                "checks": [{"name": "http_ok", "argument": None}],
            },
            {
                "name": "Report",
                "points": 4,
                "full_marks_when": "The report explains two choices.",
                "checks": [],
            },
        ],
    }


def test_the_hash_is_the_same_for_the_same_table_and_differs_for_another() -> None:
    first = table_hash(table_json(table()))
    assert first == table_hash(table_json(table()))
    assert len(first) == 64 and first == first.lower()
    assert first != table_hash(table_json(table(Check("http_ok", None))))


def test_a_version_key_is_the_attempt_and_the_time_modified() -> None:
    row = Submission(32, 21, 3, "submitted", 0, 1795610928, "notmarked", None, ())
    assert version_key(row) == "3:1795610928"


# --- Moodle and database faults (T20) -----------------------------------------------------------


def test_moodle_unreachable_asks_for_a_retry_and_closes_the_connection() -> None:
    database = NoKeys()
    with pytest.raises(Retry) as raised:
        handle(FakeMoodle(failure=MoodleUnreachable("x")), database)
    assert raised.value.code == "moodle_unreachable" and database.closed


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (TokenInvalid("x"), "moodle_token_invalid"),
        (PermissionDenied("x"), "moodle_permission_denied"),
    ],
)
def test_a_refusal_by_moodle_fails_the_job_with_a_stable_code(
    failure: Exception, code: str
) -> None:
    with pytest.raises(Failed) as raised:
        handle(FakeMoodle(failure=failure))
    assert raised.value.code == code


def test_a_course_moodle_does_not_show_fails_the_job() -> None:
    with pytest.raises(Failed) as raised:
        handle(FakeMoodle(course_found=False))
    assert raised.value.code == "course_not_found"


def test_a_site_not_set_up_in_the_environment_fails_before_anything_is_read() -> None:
    moodle = FakeMoodle()
    with pytest.raises(Failed) as raised:
        handle(moodle, the_job=job(site="moodle45"))
    assert raised.value.code == "moodle_site_not_configured"
    assert moodle.functions == []


def test_a_database_that_cannot_be_reached_asks_for_a_retry() -> None:
    psycopg = pytest.importorskip("psycopg")

    def refuse() -> Any:
        raise psycopg.OperationalError("connection refused: password=pw")

    handler = fetch_handler(refuse, lambda: FakeMoodle(), ENV)
    with pytest.raises(Retry) as raised:
        handler(JobContext(job(), threading.Event()))
    assert raised.value.code == "database_unavailable"


def test_with_no_confirmed_assignment_no_submission_is_read() -> None:
    moodle = FakeMoodle()
    handle(moodle)
    assert "mod_assign_get_submissions" not in moodle.functions
    assert moodle.downloads == []

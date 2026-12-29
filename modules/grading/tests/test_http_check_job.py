"""The http_check job without a database (FR-G-02; design §5.3, §9.3; §13 row 16; T33).

The http_ok check itself is the merged `check_http_ok` (tested in test_http_ok.py); here it is
replaced by a fake that returns a fixed result. Test data only.
"""

from __future__ import annotations

import threading
import uuid
from contextlib import nullcontext
from typing import Any

import pytest

from contracts import Check, Criterion, MarkingTable
from grading.http_ok import HttpOkResult
from grading.jobs.fetch_job import http_ok_checks
from grading.jobs import http_check_job
from grading.jobs.http_check_job import evidence, http_check_handler
from grading.jobs.queue import Job
from grading.jobs.runner import Failed, JobContext, Retry

RUN = uuid.UUID(int=9)
URL = "https://demo.example.invalid/learner-21"
PASS = HttpOkResult("pass", None, 200, 412)


def job(payload: dict[str, Any]) -> Job:
    return Job(
        uuid.uuid4(), uuid.uuid4(), "http_check", "moodle53", 6, uuid.uuid4(), payload,
        "running", 1, 5, "w", None,
    )  # fmt: skip


def payload(**change: Any) -> dict[str, Any]:
    return {
        "check_run": str(RUN),
        "demo_url": URL,
        "checks": [{"key": "1.1", "arg": "demo_url"}],
    } | change


@pytest.fixture(autouse=True)
def drafts(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Storing a result queues the version's draft (tested on PostgreSQL); here it is recorded."""
    queued: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        http_check_job,
        "queue_draft",
        lambda database, settings, *ids: queued.append(ids),
    )
    return queued


class Database:
    def __init__(self, held: bool = True, check_job: bool = False) -> None:
        self.check_job = check_job
        self.rows: list[tuple[Any, ...]] = []
        self.closed = False
        self.held = held

    def execute(self, query: str, params: Any = None) -> Any:
        if "type = 'check'" in query:
            return LeaseCursor(self.check_job)
        if "SELECT 1 FROM grading.job" in query:
            assert "FOR UPDATE" in query
            assert params[1:] == ("w", 1)
            return LeaseCursor(self.held)
        assert "INSERT INTO grading.submission_check" in query
        assert (
            "'http_ok'" in query and "false" in query
        )  # the name and learner_originated
        self.rows.append(params)

    def transaction(self) -> Any:
        return nullcontext()

    def close(self) -> None:
        self.closed = True


class LeaseCursor:
    def __init__(self, held: bool) -> None:
        self.held = held

    def fetchone(self) -> tuple[int] | None:
        return (1,) if self.held else None


def run(
    the_payload: dict[str, Any],
    result: HttpOkResult = PASS,
    database: Database | None = None,
    lost: bool = False,
    held: bool = True,
) -> tuple[Database, list[object]]:
    db = database or Database(held)
    asked: list[object] = []

    def check(url: object) -> HttpOkResult:
        asked.append(url)
        return result

    lease_lost = threading.Event()
    if lost:
        lease_lost.set()
    http_check_handler(lambda: db, check)(JobContext(job(the_payload), lease_lost))
    return db, asked


# --- what is checked and stored -----------------------------------------------------------------


def test_a_working_demo_is_a_pass_with_the_tools_own_evidence() -> None:
    db, asked = run(payload())
    assert asked == [URL]
    assert db.rows == [
        (RUN, "1.1", "demo_url", "pass", None, "HTTP 200 in 412 ms", 412)
    ]
    assert db.closed


def test_storing_the_result_queues_the_versions_draft(
    drafts: list[tuple[Any, ...]],
) -> None:
    run(payload())
    ((run_id, site, course, version, check_run),) = drafts
    assert (site, course, check_run) == ("moodle53", 6, RUN)
    assert version is not None and run_id is not None


def test_a_run_with_sandbox_checks_leaves_its_draft_for_later(
    drafts: list[tuple[Any, ...]],
) -> None:
    db, _ = run(payload(), database=Database(check_job=True))
    assert db.rows and drafts == []


def test_a_job_whose_lease_was_lost_stores_and_queues_nothing(
    drafts: list[tuple[Any, ...]],
) -> None:
    db, _ = run(payload(), lost=True)
    assert db.rows == [] and drafts == []


def test_an_expired_database_lease_stores_and_queues_nothing(
    drafts: list[tuple[Any, ...]],
) -> None:
    db, asked = run(payload(), held=False)
    assert asked == [URL]  # the local lease_lost event remained unset
    assert db.rows == [] and drafts == []


@pytest.mark.parametrize(
    ("result", "row"),
    [
        (
            HttpOkResult("fail", "status_not_2xx", 404, 120),
            ("fail", "status_not_2xx", "HTTP 404 in 120 ms", 120),
        ),
        (
            HttpOkResult("fail", "timeout", None, 10000),
            ("fail", "timeout", "No HTTP answer (timeout) after 10000 ms", 10000),
        ),
        (
            HttpOkResult("error", "address_not_public", None, 3),
            (
                "error",
                "address_not_public",
                "No HTTP answer (address_not_public) after 3 ms",
                3,
            ),
        ),
    ],
    ids=["404", "timeout", "a lab address"],
)
def test_a_demo_that_does_not_work_is_stored_as_a_result_not_retried(
    result: HttpOkResult, row: tuple[Any, ...]
) -> None:
    db, _ = run(payload(), result)
    assert [r[3:] for r in db.rows] == [row]


def test_each_http_ok_check_of_the_table_gets_its_row() -> None:
    checks = [{"key": "1.1", "arg": "demo_url"}, {"key": "3.2", "arg": "demo_url"}]
    db, asked = run(payload(checks=checks))
    assert len(asked) == 1  # one request for both checks
    assert [r[1] for r in db.rows] == ["1.1", "3.2"]


def test_the_evidence_never_holds_page_content() -> None:
    assert evidence(HttpOkResult("pass", None, 204, 7)) == "HTTP 204 in 7 ms"
    assert (
        len(evidence(HttpOkResult("error", "too_many_redirects", None, 10000))) <= 500
    )


def test_a_lost_lease_stores_nothing() -> None:
    db, asked = run(payload(), lost=True)
    assert asked == [URL] and db.rows == []


@pytest.mark.parametrize(
    "bad",
    [
        {"check_run": "not-a-uuid"},
        {"demo_url": None},
        {"demo_url": ["https://x.invalid"]},
        {"checks": []},
        {"checks": [{"key": "1.1; DROP TABLE x", "arg": "demo_url"}]},
        {"checks": [{"arg": "demo_url"}]},
        {"checks": [{"key": "1.1", "arg": 5}]},
        {"checks": "1.1"},
    ],
    ids=[
        "bad run",
        "no link",
        "a list as link",
        "no checks",
        "a key that is not a key",
        "no key",
        "an argument that is not text",
        "checks not a list",
    ],
)
def test_a_payload_the_fetch_did_not_write_fails_the_job_without_checking(
    bad: dict[str, Any],
) -> None:
    with pytest.raises(Failed) as raised:
        run(payload(**bad))
    assert raised.value.code == "bad_payload"


def test_a_database_that_cannot_be_reached_asks_for_a_retry() -> None:
    psycopg = pytest.importorskip("psycopg")

    def refuse() -> Any:
        raise psycopg.OperationalError("connection refused: password=pw")

    handler = http_check_handler(refuse, lambda url: PASS)
    with pytest.raises(Retry) as raised:
        handler(JobContext(job(payload()), threading.Event()))
    assert raised.value.code == "database_unavailable"


# --- which checks a marking table asks for ------------------------------------------------------


def test_the_check_key_is_criterion_and_check_counted_from_one() -> None:
    table = MarkingTable(
        "table",
        (
            Criterion(
                "Repository",
                2,
                "The repository has a README.",
                (Check("repo_clone", None),),
            ),
            Criterion("Report", 2, "The report explains two choices.", ()),
            Criterion(
                "Working demo",
                6,
                "The demo link opens the app.",
                (Check("repo_file", "app.py"), Check("http_ok", "demo_url")),
            ),
        ),
        10,
    )
    assert http_ok_checks(table) == [("3.2", "demo_url")]

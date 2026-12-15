"""Stored check runs (`checker.run`; PRD §C2.5, FR-C-09, SEC-02; checker design §5.1).

The SQL runs only when TEST_DATABASE_URL names an empty PostgreSQL 16 database, like the tests of
`libs/db_migrate`. Without the variable those tests are skipped and show nothing about the SQL.
"""

from __future__ import annotations

import datetime
import os
import re
import sys
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from checker import __version__, runs
from db_migrate.discovery import discover
from db_migrate.postgres import open_store
from db_migrate.runner import down, up
from db_migrate.tests.test_postgres import require_empty

REPO = Path(__file__).resolve().parents[3]
MIGRATIONS = REPO / "modules" / "checker" / "migrations"
URL = os.environ.get("TEST_DATABASE_URL", "")
TODAY = datetime.date(2026, 12, 11)
ISS = "https://moodle.invalid"
MENTOR = runs.Owner(iss=ISS, context_id="7", sub="mentor-1")
UPLOAD = runs.Source(kind="mbz", name="course.mbz", upload="3f2a.mbz")

needs_database = pytest.mark.skipif(
    not URL, reason="TEST_DATABASE_URL is not set: SQL not tested"
)


def migrations() -> list[Any]:
    return [m for m in discover(REPO) if m.area in ("shared", "checker")]


def revert(area: str) -> None:
    with open_store(URL, write=True) as store:
        while down(store, migrations(), area) is not None:
            pass


@pytest.fixture
def db() -> Iterator[Any]:
    """A migrated database that was checked to be empty, and is left empty again."""
    import psycopg

    with psycopg.connect(URL, autocommit=True) as connection:
        require_empty(
            connection
        )  # before the `try`: a refused database is never cleaned
        try:
            with open_store(URL, write=True) as store:
                up(store, migrations())
            yield connection
        finally:
            revert("checker")
            revert("shared")
            connection.execute("DROP TABLE IF EXISTS shared.schema_migration")
            connection.execute("DROP SCHEMA IF EXISTS shared")


def test_the_runner_finds_the_checker_migration() -> None:
    assert "checker/0001_run" in [f"{m.area}/{m.name}" for m in migrations()]


@pytest.mark.parametrize("name", ["", "a/course.mbz", "a\\course.mbz", ".", ".."])
def test_a_source_name_is_a_file_name_never_a_path(name: str) -> None:
    with pytest.raises(ValueError):
        runs.Source(kind="mbz", name=name)


def test_a_name_that_could_disguise_itself_is_refused() -> None:
    for name in ("a" * 256, "a\nb.mbz", "a\x1b[0m.mbz", "a\u202ezbm.exe", "a\x00"):
        with pytest.raises(ValueError):
            runs.Source(kind="mbz", name=name)
    runs.Source(kind="mbz", name="é" * 255)  # any visible text up to the limit


@pytest.mark.parametrize("results", [None, {"when": TODAY}, {"share": float("nan")}])
def test_a_success_without_json_results_is_refused_before_the_database(
    results: Any,
) -> None:
    with pytest.raises(ValueError):
        runs.end(None, uuid4(), "succeeded", results)  # type: ignore[arg-type]


@pytest.mark.parametrize("limit", [-1, 0, runs.LIST_LIMIT + 1])
def test_a_list_limit_outside_the_range_is_refused(limit: int) -> None:
    with pytest.raises(ValueError):
        runs.list_for_course(None, iss=ISS, context_id="7", limit=limit)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "upload", ["", "/tmp/x", "../x", "a/b", ".", "..", "x y", "x\n"]
)
def test_an_upload_reference_stays_in_the_upload_folder(upload: str) -> None:
    with pytest.raises(ValueError):
        runs.Source(kind="mbz", name="course.mbz", upload=upload)


def test_only_a_package_or_a_backup_can_be_checked() -> None:
    with pytest.raises(ValueError):
        runs.Source(kind="zip", name="course.zip")  # type: ignore[arg-type]


@pytest.mark.parametrize("missing", ["iss", "context_id", "sub"])
def test_an_owner_is_complete(missing: str) -> None:
    parts = {"iss": ISS, "context_id": "7", "sub": "mentor-1", missing: ""}
    with pytest.raises(ValueError):
        runs.Owner(**parts)


@needs_database
def test_a_new_run_is_queued_and_read_back(db: Any) -> None:
    run_id = runs.create(db, UPLOAD, TODAY, MENTOR)
    run = runs.get_for_course(db, run_id, iss=ISS, context_id="7")
    assert run is not None
    assert (run.status, run.source, run.owner) == ("queued", UPLOAD, MENTOR)
    assert (run.run_date, run.version, run.results) == (TODAY, __version__, None)


@needs_database
@pytest.mark.parametrize(
    ("iss", "context_id"),
    [(ISS, "8"), ("https://other.invalid", "7")],
    ids=["another course", "the same number on another Moodle"],
)
def test_another_course_cannot_read_a_run(db: Any, iss: str, context_id: str) -> None:
    run_id = runs.create(db, UPLOAD, TODAY, MENTOR)
    assert runs.get_for_course(db, run_id, iss=iss, context_id=context_id) is None
    assert runs.list_for_course(db, iss=iss, context_id=context_id) == []


@needs_database
def test_a_command_line_run_is_shown_to_no_course(db: Any) -> None:
    run_id = runs.create(db, runs.Source(kind="package", name="package"), TODAY)
    assert runs.get_for_course(db, run_id, iss=ISS, context_id="7") is None


@needs_database
def test_an_unknown_run_is_not_found(db: Any) -> None:
    assert runs.get_for_course(db, uuid4(), iss=ISS, context_id="7") is None


@needs_database
def test_each_queued_run_is_claimed_once_oldest_first(db: Any) -> None:
    first = runs.create(db, UPLOAD, TODAY, MENTOR)
    second = runs.create(db, UPLOAD, TODAY, MENTOR)
    claimed = [runs.claim_next(db), runs.claim_next(db)]
    assert [(r.id, r.status) for r in claimed if r] == [
        (first, "running"),
        (second, "running"),
    ]
    assert runs.claim_next(db) is None


@needs_database
def test_a_second_worker_skips_a_run_that_is_being_claimed(db: Any) -> None:
    """Without SKIP LOCKED the second claim waits for the first, and times out here."""
    import psycopg

    first = runs.create(db, UPLOAD, TODAY, MENTOR)
    second = runs.create(db, UPLOAD, TODAY, MENTOR)
    db.execute("SET lock_timeout = '2s'")
    with psycopg.connect(URL) as worker:  # not autocommit: its claim stays open
        held = runs.claim_next(worker)
        other = runs.claim_next(db)
        worker.rollback()
    assert held is not None and held.id == first
    assert other is not None and other.id == second


@needs_database
@pytest.mark.parametrize("status", ["succeeded", "failed"])
def test_a_claimed_run_is_ended_once(db: Any, status: str) -> None:
    run_id = runs.create(db, UPLOAD, TODAY, MENTOR)
    runs.claim_next(db)
    results = {"summary": {"errors": 1}}
    runs.end(db, run_id, status, results)  # type: ignore[arg-type]
    run = runs.get_for_course(db, run_id, iss=ISS, context_id="7")
    assert run is not None and (run.status, run.results) == (status, results)
    with pytest.raises(runs.RunNotRunning):
        runs.end(db, run_id, "failed", None)


@needs_database
def test_a_queued_run_cannot_be_ended(db: Any) -> None:
    run_id = runs.create(db, UPLOAD, TODAY, MENTOR)
    with pytest.raises(runs.RunNotRunning):
        runs.end(db, run_id, "succeeded", {})


@needs_database
@pytest.mark.parametrize(
    "change",
    [
        "status = 'done'",
        "status = 'succeeded'",  # a success has its results
        "lti_iss = NULL",
        'input = \'{"kind": "mbz"}\'',
        'input = \'{"kind": "mbz", "name": "a/b"}\'',
        'input = \'{"kind": "mbz", "name": "b", "upload": "../b"}\'',
        'input = \'{"kind": "mbz", "name": "."}\'',
        'input = \'{"kind": "mbz", "name": 5}\'',
        'input = \'{"kind": "mbz", "name": "b", "upload": 5}\'',
        'input = \'{"kind": "mbz", "name": "b", "url": "x"}\'',
        'input = \'{"kind": "mbz", "name": "a\\nb"}\'',
        'input = \'{"kind": "mbz", "name": "a\\u202eb"}\'',
        'input = \'{"kind": "mbz", "name": "a\\u2028b"}\'',
        'input = \'{"kind": "mbz", "name": "a\\u2029b"}\'',
        'input = \'{"kind": "mbz", "name": "a\\u200bb"}\'',
        'input = \'{"kind": "mbz", "name": "a\\ufeffb"}\'',
        "input = '\"text\"'",
    ],
)
def test_the_table_refuses_a_wrong_value(db: Any, change: str) -> None:
    import psycopg

    runs.create(db, UPLOAD, TODAY, MENTOR)
    with pytest.raises(psycopg.errors.IntegrityError):
        db.execute(f"UPDATE checker.run SET {change}")  # noqa: S608 - fixed text above


@needs_database
def test_down_removes_the_checker_schema_and_up_makes_it_again(db: Any) -> None:
    count = "SELECT count(*) FROM pg_namespace WHERE nspname = 'checker'"
    revert("checker")
    assert db.execute(count).fetchone() == (0,)
    with open_store(URL, write=True) as store:
        up(store, migrations())
    assert db.execute(count).fetchone() == (1,)


# Every character Python calls a format character or a line or paragraph separator.
HIDDEN = [
    chr(n)
    for n in range(sys.maxunicode + 1)
    if unicodedata.category(chr(n)) in ("Cf", "Zl", "Zp")
]


@pytest.mark.parametrize("character", ["\u2028", "\u2029", "\u200b", "\ufeff"])
def test_a_separator_or_invisible_character_in_a_name_is_refused(
    character: str,
) -> None:
    with pytest.raises(ValueError):
        runs.Source("mbz", f"week{character}1.mbz")


def test_the_table_refuses_every_hidden_character_the_code_refuses() -> None:
    sql = (MIGRATIONS / "0002_run_name.up.sql").read_text(encoding="utf-8")
    [pattern] = re.findall(r"!~ '(.*)'", sql)
    # PostgreSQL's [:cntrl:] has no Python spelling; the listed characters are what is compared.
    listed = re.compile(pattern.replace("[:cntrl:]", ""))
    assert [f"U+{ord(c):04X}" for c in HIDDEN if not listed.fullmatch(c)] == []


def test_results_nested_too_deeply_are_refused_before_the_database() -> None:
    deep: dict[str, Any] = {}
    for _ in range(100_000):
        deep = {"a": deep}
    with pytest.raises(ValueError, match="JSON"):
        runs.end(object(), uuid4(), "succeeded", deep)  # type: ignore[arg-type]

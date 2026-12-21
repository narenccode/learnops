"""FR-S-03 (part), OPS-10: every stored package version waits for validation and the worker does it.

Validation is queued for the worker (design section 12 item 36): the request that saves a version only
stores it, with `validation_state = queued`. These run only when TEST_DATABASE_URL names an empty
PostgreSQL 16 database (see test_studio_migration.py); without it they are skipped and show nothing about
the SQL. Only the B1 rules run here; the checker's rules wait for Module 2's shared library.
"""

from __future__ import annotations

import dataclasses
import io
import logging
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from media_storage.local import LocalStore

from studio.validations import read_validation
from studio import messages, validations
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Author, create_package, save_version
from test_package_store import B82, folder
from test_studio_migration import ISS, needs_database, one

AUTHOR = Author(iss=ISS, sub="mentor-1")
SETTINGS = Settings.from_env({})
PLANTED = Path(__file__).resolve().parents[3] / "testdata" / "b8-3-planted-errors"
pytestmark = needs_database


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.store = LocalStore(tmp_path / "store")
        self.link = course(db, 42)
        self.count = 0

    def stored(self, source: Path = B82) -> Any:
        """A new package whose version 1 is made from `source`."""
        self.count += 1
        return create_package(
            self.db, self.store, self.link, f"pkg-{self.count}", source, AUTHOR
        )

    def run(self, worker: str = "worker-a") -> bool:
        return validations.process_one(self.db, self.store, SETTINGS, worker_id=worker)

    def state(self, version_id: Any) -> Any:
        found = self.db.execute(
            "SELECT validation_state, validation_result, validation_attempts, "
            "validation_claimed_by FROM studio.package_version WHERE id = %s",
            (version_id,),
        ).fetchone()
        assert found is not None
        return found


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


def broken(tmp_path: Path) -> Path:
    """The sample package with a body file that course.yaml names removed."""
    target = folder(tmp_path, "broken")
    (target / "weeks" / "01-guide.md").unlink()
    return target


def test_a_new_version_waits_for_validation(world: World) -> None:
    made = world.stored()
    assert world.state(made.current.id) == ("queued", None, 0, None)


def test_the_worker_records_that_a_good_package_has_no_errors(world: World) -> None:
    made = world.stored()
    assert world.run() is True
    state, result, attempts, _ = world.state(made.current.id)
    assert (state, attempts) == ("done", 1)
    assert result["ok"] is True and result["errors"] == []
    assert result["not_checked"], "the rules that did not run are always listed"
    assert world.run() is False  # nothing is left


def test_errors_are_recorded_per_item(world: World) -> None:
    made = world.stored(broken(world.tmp_path))
    world.run()
    state, result, _, _ = world.state(made.current.id)
    assert state == "done" and result["ok"] is False
    error = result["errors"][0]
    assert set(error) == {"code", "rule", "message", "fix_hint", "location", "idnumber"}
    assert error["idnumber"] == "wk-01-guide"
    assert error["message"] and error["fix_hint"]


def test_every_save_is_validated_again(world: World) -> None:
    made = world.stored()
    world.run()
    saved = save_version(
        world.db,
        world.store,
        world.link,
        made.id,
        folder(world.tmp_path, "next", "More text."),
        AUTHOR,
        base_number=1,
    )
    assert world.state(saved.id)[0] == "queued"
    assert world.state(made.current.id)[0] == "done"


def test_the_oldest_version_is_validated_first(world: World) -> None:
    first, second = world.stored(), world.stored()
    world.run()
    assert world.state(first.current.id)[0] == "done"
    assert world.state(second.current.id)[0] == "queued"


def test_a_stored_file_that_changed_fails_with_a_sentence(world: World) -> None:
    made = world.stored()
    world.store.put_file(made.current.storage_path, B82 / "course.yaml")
    world.run()
    state, result, _, _ = world.state(made.current.id)
    assert state == "failed"
    assert result == {"messages": [messages.STORE_CONTENT_CHANGED]}


def test_a_stored_file_that_is_missing_fails_with_a_sentence(world: World) -> None:
    made = world.stored()
    world.store.delete(made.current.storage_path)
    world.run()
    state, result, _, _ = world.state(made.current.id)
    assert state == "failed"
    assert result == {"messages": [messages.VALIDATION_STORAGE_READ_FAILED]}


def test_a_claimed_version_is_not_taken_twice(world: World) -> None:
    world.stored()
    assert validations.claim_next(world.db, "worker-a", lease_seconds=60) is not None
    assert validations.claim_next(world.db, "worker-b", lease_seconds=60) is None


def test_a_lease_that_ran_out_is_taken_again_then_given_up(world: World) -> None:
    made = world.stored()
    for attempt in range(1, validations.MAX_ATTEMPTS + 1):
        job = validations.claim_next(world.db, "worker-a", lease_seconds=0)
        assert job is not None and job.attempts == attempt
    assert validations.claim_next(world.db, "worker-a", lease_seconds=0) is None
    state, result, _, _ = world.state(made.current.id)
    assert state == "failed"
    assert result == {
        "messages": [
            messages.VALIDATION_GAVE_UP.format(attempts=validations.MAX_ATTEMPTS)
        ]
    }


def test_a_worker_that_lost_the_version_records_nothing(world: World) -> None:
    made = world.stored()
    validations.claim_next(world.db, "worker-a", lease_seconds=0)
    validations.claim_next(world.db, "worker-b", lease_seconds=60)
    assert not validations.finish(
        world.db, made.current.id, "worker-a", "done", {"ok": True}
    )
    assert world.state(made.current.id)[:2] == ("running", None)


def test_a_validation_that_outlives_its_first_lease_is_not_taken_by_another_worker(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = world.stored()
    taken: list[object] = []
    real = validations.validate_package

    def slow(*args: Any, **kwargs: Any) -> Any:
        time.sleep(3)  # twice the lease
        taken.append(validations.claim_next(world.db, "worker-b", lease_seconds=60))
        return real(*args, **kwargs)

    monkeypatch.setattr(validations, "validate_package", slow)
    short = dataclasses.replace(SETTINGS, worker_lease_seconds=1.5)
    assert validations.process_one(world.db, world.store, short, worker_id="worker-a")
    assert taken == [None]
    state, _, attempts, _ = world.state(made.current.id)
    assert (state, attempts) == ("done", 1)


def test_a_finished_version_names_no_worker(world: World) -> None:
    made = world.stored()
    world.run()
    assert world.state(made.current.id)[3] is None


def test_the_log_holds_no_text_of_the_package(
    world: World, log_stream: io.StringIO
) -> None:
    world.stored(broken(world.tmp_path))
    world.run()
    logged = log_stream.getvalue()
    assert "validation_finished" in logged
    assert "01-guide" not in logged and "wk-01" not in logged


@pytest.mark.parametrize(
    "change",
    [
        "validation_state = 'maybe'",
        "validation_state = 'running'",  # no worker and no lease
        "validation_state = 'done'",  # no result
    ],
)
def test_a_wrong_validation_state_is_refused(world: World, change: str) -> None:
    import psycopg

    made = world.stored()
    with pytest.raises(psycopg.errors.CheckViolation):
        world.db.execute(
            f"UPDATE studio.package_version SET {change} WHERE id = %s",  # noqa: S608
            (made.current.id,),
        )
    assert one(world.db, "SELECT count(*) FROM studio.package_version") == 1


# --- the checker's rules, from libs/course_rules (design item 10) --------------------------------


def test_a_good_package_has_no_checker_finding_and_lists_what_was_not_checked(
    world: World,
) -> None:
    made = world.stored()
    world.run()
    result = world.state(made.current.id)[1]
    assert result["ok"] is True and result["rules_ran"] is True
    assert result["findings"] == []
    assert result["rules_not_checked"], "for example CK-07 without the template course"


def test_a_checker_finding_is_recorded_for_its_item(world: World) -> None:
    made = world.stored(PLANTED / "ck-09-marking-table-sum" / "package")
    world.run()
    result = world.state(made.current.id)[1]
    assert result["ok"] is False
    assert [(f["rule"], f["idnumber"]) for f in result["findings"]] == [
        ("CK-09", "wk-02-task")
    ]
    assert result["findings"][0]["message"] and result["findings"][0]["fix_hint"]


def test_the_checker_rules_do_not_run_on_a_package_that_fails_b1(world: World) -> None:
    made = world.stored(broken(world.tmp_path))
    world.run()
    result = world.state(made.current.id)[1]
    assert result["rules_ran"] is False and result["findings"] == []


def test_the_recorded_result_can_be_read_back(world: World) -> None:
    made = world.stored()
    assert read_validation(world.db, made.current.id) == ("queued", None)
    world.run()
    state, result = read_validation(world.db, made.current.id)
    assert state == "done" and result is not None and result["ok"] is True

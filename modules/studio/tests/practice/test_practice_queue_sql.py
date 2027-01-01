"""FR-S-12 (slice 3b, design 15.2 and OPS-10): the worker takes a queued draft, asks the model and stores the answer.

The fake model only; the package is the B8.2 sample stored as a version. These run only when TEST_DATABASE_URL
names an empty PostgreSQL 16 database (see test_studio_migration.py); without it they are skipped.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import model_interface as model
import pytest
from media_storage.local import LocalStore
from model_interface.providers import get_provider
from test_package_store import B82
from test_practice_tasks import question
from test_studio_migration import ISS, needs_database, one

from studio.config import Settings
from studio.package_store import Author, create_package
from studio.package_zip import export_zip
from studio.practice import queue, store, tasks, week

pytestmark = needs_database

MENTOR = Author(iss=ISS, sub="mentor-1")
ON = Settings.from_env({"STUDIO_PRACTICE_ENABLED": "true"})
OFF = Settings.from_env({})
THREE = {"questions": [question(question=f"Question {n}?") for n in (1, 2, 3)]}
TOO_MANY = {"questions": [question(question=f"Question {n}?") for n in range(1, 6)]}


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.media = LocalStore(tmp_path / "store")
        made = create_package(db, self.media, course(db, 42), "pkg", B82, MENTOR)
        assert made.current is not None
        self.package_id, self.version_id = made.id, made.current.id
        archive = tmp_path / "b82.zip"
        export_zip(B82, archive)
        self.week = week.week_of(archive, "wk-01")

    def request(
        self, week_slug: str = "wk-01", kind: str = "question_set", count: int = 3
    ) -> Any:
        return store.create_draft(
            self.db,
            package_id=self.package_id,
            package_version_id=self.version_id,
            week_slug=week_slug,
            kind=kind,
            max_items=count,
            requested_by=MENTOR,
        )

    def inputs(self, count: int = 3) -> dict[str, Any]:
        title, text = self.week
        return {"week_title": title, "week_text": text, "max_items": count}

    def answer(
        self, data: dict[str, Any], kind: str = "question_set", count: int = 3
    ) -> Any:
        fake: Any = get_provider()
        fake.add_response(tasks.TASKS[kind], self.inputs(count), data)
        return fake

    def run(self, worker: str = "worker-a", settings: Settings = ON) -> bool:
        return queue.process_one(self.db, self.media, settings, worker_id=worker)

    def row(self, draft_id: Any) -> dict[str, Any]:
        found = self.db.execute(
            "SELECT state, attempts, claimed_by, lease_expires_at, failure, provider, model, "
            "prompt_version, jsonb_array_length(card) FROM studio.practice_draft WHERE id = %s",
            (draft_id,),
        ).fetchone()
        keys = (
            "state",
            "attempts",
            "claimed_by",
            "lease",
            "failure",
            "provider",
            "model",
            "prompt",
            "items",
        )
        return dict(zip(keys, found, strict=True))

    def lease_ran_out(self, draft_id: Any) -> None:
        self.db.execute(
            "UPDATE studio.practice_draft SET lease_expires_at = now() - interval '1 second' WHERE id = %s",
            (draft_id,),
        )


@pytest.fixture
def world(
    db: Any, course: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> World:
    monkeypatch.setattr(queue, "_next_purge", 0.0)
    return World(db, course, tmp_path)


def test_the_worker_drafts_the_oldest_queued_set_and_keeps_where_it_came_from(
    world: World,
) -> None:
    first, second = world.request(), world.request()
    world.answer(THREE)
    assert world.run() is True
    done, waiting = world.row(first), world.row(second)
    assert (done["state"], done["items"], done["attempts"]) == ("ready", 3, 1)
    assert (done["provider"], done["model"]) == ("fake", "fake-model")
    assert done["prompt"] and done["failure"] is None
    assert done["claimed_by"] is None and done["lease"] is None  # the claim is let go
    assert (waiting["state"], waiting["attempts"]) == ("queued", 0)


def test_the_model_is_asked_with_the_weeks_title_and_text_and_the_number_asked_for(
    world: World,
) -> None:
    world.request(count=3)
    fake = world.answer(THREE)
    world.run()
    (sent,) = fake.requests
    assert sent.task == "studio_practice_question_set"
    assert dict(sent.inputs) == world.inputs(3)
    assert "smallest useful version" in sent.inputs["week_text"]


def test_a_queue_with_nothing_in_it_is_false(world: World) -> None:
    assert world.run() is False


def test_with_practice_off_nothing_is_taken(world: World) -> None:
    draft_id = world.request()
    world.answer(THREE)
    assert world.run(settings=OFF) is False
    assert world.row(draft_id)["state"] == "queued"


def test_a_draft_that_another_worker_holds_is_not_taken(world: World) -> None:
    draft_id = world.request()
    world.answer(THREE)
    assert world.run(worker="worker-a") is True
    other = world.request()
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'drafting', claimed_by = 'worker-b', attempts = 1, "
        "lease_expires_at = now() + interval '1 hour' WHERE id = %s",
        (other,),
    )
    assert world.run(worker="worker-a") is False
    assert world.row(other)["claimed_by"] == "worker-b"
    assert world.row(draft_id)["state"] == "ready"


def test_a_draft_whose_worker_stopped_is_taken_again(world: World) -> None:
    draft_id = world.request()
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'drafting', claimed_by = 'worker-gone', attempts = 1, "
        "lease_expires_at = now() + interval '1 hour' WHERE id = %s",
        (draft_id,),
    )
    world.lease_ran_out(draft_id)
    world.answer(THREE)
    assert world.run(worker="worker-b") is True
    assert (world.row(draft_id)["state"], world.row(draft_id)["attempts"]) == (
        "ready",
        2,
    )


def test_a_draft_that_stops_its_worker_three_times_is_failed_with_a_sentence(
    world: World,
) -> None:
    draft_id = world.request()
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'drafting', claimed_by = 'worker-gone', attempts = 3 "
        "WHERE id = %s",
        (draft_id,),
    )
    world.lease_ran_out(draft_id)
    assert world.run() is False
    failed = world.row(draft_id)
    assert (
        failed["state"] == "failed"
        and failed["claimed_by"] is None
        and failed["lease"] is None
    )
    assert "3" in failed["failure"] and "ask again" in failed["failure"].lower()


def test_a_week_that_is_not_in_the_package_fails_the_draft_and_asks_no_model(
    world: World,
) -> None:
    draft_id = world.request(week_slug="wk-99")
    fake: Any = get_provider()
    assert world.run() is True
    failed = world.row(draft_id)
    assert failed["state"] == "failed" and "wk-99" in failed["failure"]
    assert fake.requests == []


def test_a_model_that_cannot_be_reached_fails_the_draft_with_a_sentence(
    world: World,
) -> None:
    draft_id = world.request()
    fake: Any = get_provider()
    fake.fail_next(model.ProviderUnavailable("the model is down at 10.0.0.1"))
    assert world.run() is True
    failed = world.row(draft_id)
    assert failed["state"] == "failed" and "ask again" in failed["failure"].lower()
    assert "10.0.0.1" not in failed["failure"]  # nothing the model or the network said


def test_an_answer_that_breaks_the_checks_fails_the_draft_and_stores_nothing(
    world: World,
) -> None:
    draft_id = world.request(count=3)
    world.answer(TOO_MANY, count=3)
    assert world.run() is True
    failed = world.row(draft_id)
    assert (failed["state"], failed["items"], failed["provider"]) == ("failed", 0, None)
    assert "3" in failed["failure"] and "5" in failed["failure"]
    assert "Question 1" not in failed["failure"]  # no model text in the sentence


def test_a_hosted_model_is_refused_before_any_call(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft_id = world.request()
    fake: Any = get_provider()
    monkeypatch.setattr(model, "get_provider", lambda: SimpleNamespace(name="hosted"))
    assert world.run() is True
    failed = world.row(draft_id)
    assert failed["state"] == "failed" and "lab model" in failed["failure"]
    assert fake.requests == []


def test_a_fault_in_the_step_is_not_caught_and_the_lease_stays(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As for imports and builds: the row keeps its lease, a later poll takes it again, and after three
    takes it is failed."""
    draft_id = world.request()

    def broken(*_: Any, **__: Any) -> Any:
        raise RuntimeError("a fault in the step")

    monkeypatch.setattr(model, "run", broken)
    with pytest.raises(RuntimeError):
        world.run()
    held = world.row(draft_id)
    assert (held["state"], held["attempts"], held["claimed_by"]) == (
        "drafting",
        1,
        "worker-a",
    )
    assert held["lease"] is not None


def test_drafts_that_were_dropped_or_failed_long_ago_are_deleted_now_and_then(
    world: World,
) -> None:
    old = world.request(week_slug="wk-99")
    world.run()  # fails: the week is not there
    world.db.execute(
        "UPDATE studio.practice_draft SET created_at = now() - interval '31 days' WHERE id = %s",
        (old,),
    )
    queue._next_purge = 0.0
    assert world.run() is False  # nothing to draft; the purge runs
    assert (
        one(world.db, "SELECT count(*) FROM studio.practice_draft WHERE id = %s", old)
        == 0
    )


def test_the_purge_runs_at_most_once_in_the_wait(world: World) -> None:
    first = world.request(week_slug="wk-99")
    world.run()
    world.db.execute(
        "UPDATE studio.practice_draft SET created_at = now() - interval '31 days' WHERE id = %s",
        (first,),
    )
    queue._next_purge = 0.0
    world.run()  # purges and starts the wait
    second = world.request(week_slug="wk-98")
    world.run()
    world.db.execute(
        "UPDATE studio.practice_draft SET created_at = now() - interval '31 days' WHERE id = %s",
        (second,),
    )
    world.run()  # inside the wait: left for later
    assert (
        one(
            world.db, "SELECT count(*) FROM studio.practice_draft WHERE id = %s", second
        )
        == 1
    )


def _claim(world: World, worker: str) -> Any:
    claimed = queue.claim_next(world.db, worker, lease_seconds=600)
    assert claimed is not None
    return claimed


def test_a_worker_that_lost_its_claim_cannot_save_an_answer(world: World) -> None:
    draft_id = world.request()
    first = _claim(world, "worker-a")
    world.lease_ran_out(draft_id)
    second = _claim(world, "worker-b")
    assert (first.attempt, second.attempt) == (1, 2)
    with pytest.raises(store.ClaimLost):
        store.save_answer(
            world.db,
            draft_id,
            THREE,
            prompt_version="p1",
            provider="fake",
            model="fake-model",
            claim=("worker-a", first.attempt),
        )
    held = world.row(draft_id)
    assert (held["state"], held["claimed_by"], held["items"]) == (
        "drafting",
        "worker-b",
        0,
    )
    store.save_answer(  # the worker that holds the claim still can
        world.db,
        draft_id,
        THREE,
        prompt_version="p1",
        provider="fake",
        model="fake-model",
        claim=("worker-b", second.attempt),
    )
    assert world.row(draft_id)["state"] == "ready"


def test_a_worker_that_lost_its_claim_cannot_fail_the_draft(world: World) -> None:
    draft_id = world.request()
    first = _claim(world, "worker-a")
    world.lease_ran_out(draft_id)
    second = _claim(world, "worker-b")
    with pytest.raises(store.ClaimLost):
        store.fail_draft(
            world.db, draft_id, "It did not work. Ask again.", claim=("worker-a", 1)
        )
    held = world.row(draft_id)
    assert (held["state"], held["claimed_by"], held["failure"]) == (
        "drafting",
        "worker-b",
        None,
    )
    store.fail_draft(
        world.db,
        draft_id,
        "It did not work. Ask again.",
        claim=("worker-b", second.attempt),
    )
    assert first.attempt == 1 and world.row(draft_id)["state"] == "failed"


def test_the_same_worker_taking_a_draft_again_is_a_new_claim(world: World) -> None:
    draft_id = world.request()
    first = _claim(world, "worker-a")
    world.lease_ran_out(draft_id)
    second = _claim(world, "worker-a")  # the same name, a later take
    with pytest.raises(store.ClaimLost):
        store.fail_draft(
            world.db,
            draft_id,
            "It did not work. Ask again.",
            claim=("worker-a", first.attempt),
        )
    assert world.row(draft_id)["state"] == "drafting"
    assert second.attempt == 2


def test_a_worker_whose_claim_was_taken_while_it_asked_the_model_saves_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft_id = world.request()
    world.answer(THREE)
    real_run = queue.model.run

    def run_then_lose_the_claim(*args: Any, **kwargs: Any) -> Any:
        result = real_run(*args, **kwargs)
        world.lease_ran_out(draft_id)
        _claim(world, "worker-b")
        return result

    monkeypatch.setattr(queue.model, "run", run_then_lose_the_claim)
    assert world.run("worker-a") is True
    held = world.row(draft_id)
    assert (held["state"], held["claimed_by"], held["attempts"], held["items"]) == (
        "drafting",
        "worker-b",
        2,
        0,
    )


def test_a_worker_whose_claim_was_taken_cannot_fail_the_new_holders_draft(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft_id = world.request()

    def fail_after_the_claim_moved(*args: Any, **kwargs: Any) -> Any:
        world.lease_ran_out(draft_id)
        _claim(world, "worker-b")
        raise model.ProviderUnavailable("the model is down")

    monkeypatch.setattr(queue.model, "run", fail_after_the_claim_moved)
    assert world.run("worker-a") is True
    held = world.row(draft_id)
    assert (held["state"], held["claimed_by"], held["failure"]) == (
        "drafting",
        "worker-b",
        None,
    )

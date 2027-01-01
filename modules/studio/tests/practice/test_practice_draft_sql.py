"""FR-S-12 (slice 3): the table of practice drafts and the store that reads and writes it (design 15.4).

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see
test_studio_migration.py); without it they are skipped and show nothing about the SQL.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from db_migrate.postgres import open_store
from db_migrate.runner import down, up

from studio.package_store import Author
from studio.practice import store, tasks
from test_practice_tasks import question, scenario
from test_studio_migration import (
    ISS,
    URL,
    migrations,
    needs_database,
    one,
    package,
    refused,
    version,
)

pytestmark = needs_database

MENTOR = Author(iss=ISS, sub="mentor-1")
OTHER = Author(iss=ISS, sub="mentor-2")
ANSWER = {"questions": [question(question=f"Question {n}?") for n in (1, 2, 3)]}
META = {
    "prompt_version": "studio_practice_question_set/v1",
    "provider": "lab",
    "model": "m-1",
}


class World:
    def __init__(self, db: Any, course: Any) -> None:
        self.db = db
        self.package_id = package(db, course(db, 42))
        self.version_id = version(db, self.package_id)

    def draft(self, kind: str = "question_set", max_items: int = 3, **more: Any) -> Any:
        return store.create_draft(
            self.db,
            package_id=more.pop("package_id", self.package_id),
            package_version_id=more.pop("package_version_id", self.version_id),
            week_slug=more.pop("week_slug", "week-1"),
            kind=kind,
            max_items=max_items,
            requested_by=more.pop("requested_by", MENTOR),
        )

    def ready(self, **more: Any) -> Any:
        draft_id = self.draft(**more)
        store.begin_drafting(self.db, draft_id)
        store.save_answer(self.db, draft_id, ANSWER, **META)
        return draft_id

    def state(self, draft_id: Any) -> str:
        return str(
            one(
                self.db,
                "SELECT state FROM studio.practice_draft WHERE id = %s",
                draft_id,
            )
        )

    def age(self, draft_id: Any, days: int) -> None:
        self.db.execute(
            "UPDATE studio.practice_draft SET created_at = now() - make_interval(days => %s), "
            "reviewed_at = CASE WHEN reviewed_at IS NULL THEN NULL "
            "ELSE now() - make_interval(days => %s) END WHERE id = %s",
            (days, days, draft_id),
        )


@pytest.fixture
def world(db: Any, course: Any) -> World:
    return World(db, course)


def raw_insert(world: World, **change: Any) -> Any:
    values: dict[str, Any] = {
        "package_id": world.package_id,
        "package_version_id": world.version_id,
        "week_slug": "week-1",
        "kind": "question_set",
        "max_items": 3,
        "requested_by_iss": ISS,
        "requested_by_sub": "mentor-1",
        **change,
    }
    return one(
        world.db,
        f"INSERT INTO studio.practice_draft ({', '.join(values)}) "  # noqa: S608 - fixed names
        f"VALUES ({', '.join(['%s'] * len(values))}) RETURNING id",
        *values.values(),
    )


# --- the migration -----------------------------------------------------------------------------


def test_down_removes_only_the_practice_table_and_up_brings_it_back(
    world: World,
) -> None:
    raw_insert(world)
    with open_store(URL, write=True) as migration_store:
        queue_columns = down(migration_store, migrations(), "studio")  # 0007
        assert (
            queue_columns is not None
            and queue_columns.name == "0007_practice_draft_queue"
        )
        reverted = down(migration_store, migrations(), "studio")  # 0006
        assert reverted is not None and reverted.name == "0006_practice_draft"
    exists = "SELECT to_regclass(%s) IS NOT NULL"
    assert one(world.db, exists, "studio.practice_draft") is False
    assert one(world.db, exists, "studio.import_job") is True
    assert one(world.db, "SELECT count(*) FROM studio.package") == 1
    with open_store(URL, write=True) as migration_store:
        up(migration_store, migrations())
    assert one(world.db, "SELECT count(*) FROM studio.practice_draft") == 0


QUEUE_COLUMNS = ["claimed_by", "attempts", "lease_expires_at", "failure"]
COUNT_QUEUE_COLUMNS = (
    "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'studio' "
    "AND table_name = 'practice_draft' AND column_name = ANY(%s)"
)


def test_down_of_the_queue_migration_keeps_the_drafts_and_up_brings_the_columns_back(
    world: World,
) -> None:
    draft_id = raw_insert(world)
    assert one(world.db, COUNT_QUEUE_COLUMNS, QUEUE_COLUMNS) == 4
    with open_store(URL, write=True) as migration_store:
        reverted = down(migration_store, migrations(), "studio")
        assert reverted is not None and reverted.name == "0007_practice_draft_queue"
    assert one(world.db, COUNT_QUEUE_COLUMNS, QUEUE_COLUMNS) == 0
    assert (
        one(
            world.db,
            "SELECT count(*) FROM studio.practice_draft WHERE id = %s",
            draft_id,
        )
        == 1
    )
    with open_store(URL, write=True) as migration_store:
        up(migration_store, migrations())
    assert one(world.db, COUNT_QUEUE_COLUMNS, QUEUE_COLUMNS) == 4


def test_a_failure_sentence_is_only_for_a_failed_draft_and_says_something(
    world: World,
) -> None:
    queued = raw_insert(world)
    with pytest.raises(Exception, match="failure_only_when_failed"):
        world.db.execute(
            "UPDATE studio.practice_draft SET failure = 'It did not work.' WHERE id = %s",
            (queued,),
        )
    store.fail_draft(world.db, queued, "It did not work. Ask again.")
    assert (
        one(world.db, "SELECT failure FROM studio.practice_draft WHERE id = %s", queued)
        == "It did not work. Ask again."
    )
    for blank in ("", "  "):
        other = raw_insert(world)
        with pytest.raises(Exception, match="failure_check"):
            store.fail_draft(world.db, other, blank)


def test_a_draft_that_is_drafted_lets_go_of_its_claim_and_one_that_failed_too(
    world: World,
) -> None:
    ready, failed = raw_insert(world), raw_insert(world)
    for draft_id in (ready, failed):
        world.db.execute(
            "UPDATE studio.practice_draft SET state = 'drafting', claimed_by = 'worker-a', "
            "lease_expires_at = now() + interval '1 hour' WHERE id = %s",
            (draft_id,),
        )
    store.save_answer(world.db, ready, ANSWER, **META)
    store.fail_draft(world.db, failed, "It did not work. Ask again.")
    held = (
        "SELECT claimed_by, lease_expires_at FROM studio.practice_draft WHERE id = %s"
    )
    for draft_id in (ready, failed):
        assert world.db.execute(held, (draft_id,)).fetchone() == (None, None)


# --- what the table refuses --------------------------------------------------------------------


def test_a_new_draft_waits_in_the_queue_with_an_empty_card(world: World) -> None:
    draft_id = raw_insert(world)
    assert world.state(draft_id) == "queued"
    assert (
        one(world.db, "SELECT card FROM studio.practice_draft WHERE id = %s", draft_id)
        == []
    )


@pytest.mark.parametrize(
    "change",
    [
        {"state": "finished"},
        {"kind": "branching_scenario"},
        {"kind": "poster"},
        {"week_slug": "Week 1"},
        {"week_slug": "week--1"},
        {"week_slug": ""},
        {"max_items": 0},
        {"max_items": 11},
        {"kind": "branching", "max_items": 2},
        {"requested_by_iss": ""},
        {"requested_by_sub": ""},
        {"card": "{}"},
        {"card": '"text"'},
    ],
)
def test_a_draft_with_a_wrong_value_is_refused(
    world: World, change: dict[str, Any]
) -> None:
    with refused():
        raw_insert(world, **change)


def test_a_scenario_of_three_scenes_is_accepted(world: World) -> None:
    raw_insert(world, kind="branching", max_items=3)


def test_the_version_must_belong_to_the_package(world: World) -> None:
    other = package(
        world.db,
        world.db.execute(
            "SELECT course_link_id FROM studio.package WHERE id = %s",
            (world.package_id,),
        ).fetchone()[0],
        "another-package",
    )
    foreign = version(world.db, other)
    with refused():
        raw_insert(world, package_version_id=foreign)


def test_a_package_that_has_drafts_cannot_be_deleted(world: World) -> None:
    raw_insert(world)
    with refused():
        world.db.execute(
            "DELETE FROM studio.package WHERE id = %s", (world.package_id,)
        )


@pytest.mark.parametrize("state", ["ready", "kept", "dropped", "approved"])
def test_a_drafted_set_needs_its_card_and_where_it_came_from(
    world: World, state: str
) -> None:
    with refused():  # no card
        raw_insert(world, state=state, **META)
    with refused():  # a card but no prompt, provider or model
        raw_insert(world, state=state, card='[{"id": "i1"}]')
    raw_insert(world, state=state, card='[{"id": "i1"}]', **META)


SOURCE_FIELDS = ["prompt_version", "provider", "model"]
EMPTY_VALUES = ["", " ", "\t\n"]


@pytest.mark.parametrize("field", SOURCE_FIELDS)
@pytest.mark.parametrize("value", EMPTY_VALUES, ids=["empty", "space", "tab-newline"])
def test_the_table_refuses_an_empty_or_blank_prompt_provider_or_model(
    world: World, field: str, value: str
) -> None:
    """Review of #725: these three say which prompt, provider and model made a set, so a value that says
    nothing is refused, drafted or not."""
    with refused():
        raw_insert(
            world, state="ready", card='[{"id": "i1"}]', **{**META, field: value}
        )
    with refused():
        raw_insert(
            world, **{field: value}
        )  # not drafted yet, but a value that is set must say something


@pytest.mark.parametrize("field", SOURCE_FIELDS)
@pytest.mark.parametrize("value", EMPTY_VALUES, ids=["empty", "space", "tab-newline"])
def test_saving_an_answer_with_an_empty_source_is_refused_and_changes_nothing(
    world: World, field: str, value: str
) -> None:
    draft_id = world.draft()
    store.begin_drafting(world.db, draft_id)
    with pytest.raises(tasks.PracticeError, match=field):
        store.save_answer(world.db, draft_id, ANSWER, **{**META, field: value})
    assert world.state(draft_id) == "drafting"
    found = store.get_draft(world.db, draft_id)
    assert found is not None and found.card == []
    assert (found.prompt_version, found.provider, found.model) == (None, None, None)


def test_a_review_names_the_reviewer_and_the_time_together_or_not_at_all(
    world: World,
) -> None:
    with refused():
        raw_insert(world, reviewed_by_iss=ISS)
    with refused():
        raw_insert(world, reviewed_by_iss=ISS, reviewed_by_sub="mentor-2")
    with refused():
        raw_insert(world, reviewed_at="2026-12-31T00:00:00Z")


# --- the store: one draft from request to review -----------------------------------------------


def test_a_draft_goes_from_queued_to_ready_with_its_card_and_metadata(
    world: World,
) -> None:
    draft_id = world.draft()
    store.begin_drafting(world.db, draft_id)
    assert world.state(draft_id) == "drafting"
    items = store.save_answer(world.db, draft_id, ANSWER, **META)
    found = store.get_draft(world.db, draft_id)
    assert found is not None
    assert found.state == "ready"
    assert (
        [item["id"] for item in found.card]
        == ["i1", "i2", "i3"]
        == [i["id"] for i in items]
    )
    assert (found.prompt_version, found.provider, found.model) == (
        META["prompt_version"],
        META["provider"],
        META["model"],
    )
    assert found.requested_by == MENTOR and found.reviewed_by is None
    assert (found.week_slug, found.kind, found.max_items) == (
        "week-1",
        "question_set",
        3,
    )


def test_an_answer_that_does_not_fit_is_refused_and_the_draft_stays_as_it_was(
    world: World,
) -> None:
    draft_id = world.draft(max_items=2)
    store.begin_drafting(world.db, draft_id)
    with pytest.raises(tasks.PracticeError, match="3 questions"):
        store.save_answer(
            world.db, draft_id, ANSWER, **META
        )  # three came back, two were asked for
    assert world.state(draft_id) == "drafting"


def test_each_step_works_only_from_the_state_before_it(world: World) -> None:
    draft_id = world.draft()
    with pytest.raises(tasks.PracticeError, match="queued"):
        store.begin_drafting(world.db, world.ready())  # already ready
    with pytest.raises(tasks.PracticeError, match="drafting"):
        store.save_answer(world.db, draft_id, ANSWER, **META)  # still queued
    with pytest.raises(tasks.PracticeError, match="ready"):
        store.mark_item(
            world.db, draft_id, "i1", "kept", MENTOR
        )  # nothing to review yet


def test_a_draft_that_cannot_be_made_is_marked_failed(world: World) -> None:
    draft_id = world.draft()
    store.begin_drafting(world.db, draft_id)
    store.fail_draft(world.db, draft_id)
    assert world.state(draft_id) == "failed"
    with pytest.raises(tasks.PracticeError):
        store.fail_draft(world.db, draft_id)  # a failed draft is final


def test_an_unknown_draft_is_reported_not_guessed(world: World) -> None:
    assert store.get_draft(world.db, uuid4()) is None
    for action in (
        lambda: store.begin_drafting(world.db, uuid4()),
        lambda: store.fail_draft(world.db, uuid4()),
        lambda: store.mark_item(world.db, uuid4(), "i1", "kept", MENTOR),
    ):
        with pytest.raises(tasks.PracticeError, match="no such draft"):
            action()


def test_the_request_is_checked_before_anything_is_written(world: World) -> None:
    with pytest.raises(tasks.PracticeError, match="poster"):
        world.draft(kind="poster")
    with pytest.raises(tasks.PracticeError, match="1 to 10"):
        world.draft(max_items=11)
    with pytest.raises(tasks.PracticeError, match="3 to 10"):
        world.draft(kind="branching", max_items=2)
    assert one(world.db, "SELECT count(*) FROM studio.practice_draft") == 0


# --- the mentor's review -----------------------------------------------------------------------


def test_keeping_an_item_marks_the_set_kept_and_names_the_reviewer(
    world: World,
) -> None:
    draft_id = world.ready()
    after = store.mark_item(world.db, draft_id, "i2", "kept", OTHER)
    assert after.state == "kept"
    assert [item["state"] for item in after.card] == ["pending", "kept", "pending"]
    assert after.reviewed_by == OTHER and after.reviewed_at is not None
    assert after.card[1]["content"]["question"] == "Question 2?"


def test_two_choices_in_a_row_both_stay(world: World) -> None:
    draft_id = world.ready()
    store.mark_item(world.db, draft_id, "i1", "kept", MENTOR)
    after = store.mark_item(world.db, draft_id, "i3", "dropped", MENTOR)
    assert [item["state"] for item in after.card] == ["kept", "pending", "dropped"]
    assert after.state == "kept"


def test_dropping_every_item_drops_the_set_and_a_change_of_mind_brings_it_back(
    world: World,
) -> None:
    draft_id = world.ready()
    for item in ("i1", "i2", "i3"):
        after = store.mark_item(world.db, draft_id, item, "dropped", MENTOR)
    assert after.state == "dropped"
    assert store.mark_item(world.db, draft_id, "i1", "pending", MENTOR).state == "ready"


def test_a_choice_on_an_item_that_is_not_there_changes_nothing(world: World) -> None:
    draft_id = world.ready()
    with pytest.raises(tasks.PracticeError, match="i9"):
        store.mark_item(world.db, draft_id, "i9", "kept", MENTOR)
    assert world.state(draft_id) == "ready"


def test_an_approved_or_failed_draft_cannot_be_reviewed(world: World) -> None:
    approved = world.ready()
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'approved' WHERE id = %s", (approved,)
    )
    with pytest.raises(tasks.PracticeError, match="approved"):
        store.mark_item(world.db, approved, "i1", "kept", MENTOR)


def test_a_scenario_is_kept_whole(world: World) -> None:
    draft_id = world.draft(kind="branching", max_items=5)
    store.begin_drafting(world.db, draft_id)
    store.save_answer(world.db, draft_id, scenario(), **META)
    after = store.mark_item(world.db, draft_id, "i1", "kept", MENTOR)
    assert after.state == "kept" and len(after.card) == 1


# --- editing one item (slice 3b-ii) -----------------------------------------------------------


def test_an_edit_replaces_the_item_and_puts_only_it_back_to_pending(
    world: World,
) -> None:
    draft_id = world.ready()
    store.mark_item(world.db, draft_id, "i1", "kept", MENTOR)
    store.mark_item(world.db, draft_id, "i2", "kept", MENTOR)
    new = question(question="A better question?")
    after = store.edit_item(world.db, draft_id, "i2", new, OTHER)
    assert [item["state"] for item in after.card] == ["kept", "pending", "pending"]
    assert after.card[1]["content"] == new
    assert after.card[0]["content"]["question"] == "Question 1?"
    assert after.state == "kept"  # the first item is still kept
    assert after.reviewed_by == OTHER and after.reviewed_at is not None


def test_editing_the_only_kept_item_sends_the_set_back_to_ready(world: World) -> None:
    draft_id = world.ready()
    store.mark_item(world.db, draft_id, "i1", "kept", MENTOR)
    assert (
        store.edit_item(world.db, draft_id, "i1", question(), MENTOR).state == "ready"
    )


def test_an_edit_in_a_dropped_set_brings_the_set_back(world: World) -> None:
    draft_id = world.ready()
    for item in ("i1", "i2", "i3"):
        store.mark_item(world.db, draft_id, item, "dropped", MENTOR)
    after = store.edit_item(world.db, draft_id, "i3", question(), MENTOR)
    assert after.state == "ready"
    assert [i["state"] for i in after.card] == ["dropped", "dropped", "pending"]


def test_an_edit_that_does_not_fit_changes_nothing(world: World) -> None:
    draft_id = world.ready()
    before = store.get_draft(world.db, draft_id)
    with pytest.raises(tasks.PracticeError, match="question"):
        store.edit_item(world.db, draft_id, "i2", question(question="x" * 400), OTHER)
    assert store.get_draft(world.db, draft_id) == before
    assert before is not None and before.reviewed_by is None


def test_an_edit_may_not_make_a_scenario_longer_than_was_asked_for(
    world: World,
) -> None:
    draft_id = world.draft(kind="branching", max_items=3)
    store.begin_drafting(world.db, draft_id)
    store.save_answer(world.db, draft_id, scenario(), **META)
    bigger = scenario()
    bigger["nodes"].append(bigger["nodes"][1] | {"id": "extra"})
    with pytest.raises(tasks.PracticeError, match="3"):
        store.edit_item(world.db, draft_id, "i1", bigger, MENTOR)


def test_an_edit_of_an_unknown_draft_or_item_is_not_found(world: World) -> None:
    with pytest.raises(tasks.PracticeNotFound):
        store.edit_item(world.db, uuid4(), "i1", question(), MENTOR)
    draft_id = world.ready()
    with pytest.raises(tasks.PracticeNotFound, match="i9"):
        store.edit_item(world.db, draft_id, "i9", question(), MENTOR)


def test_an_edit_works_only_on_a_draft_that_can_be_reviewed(world: World) -> None:
    queued = world.draft()
    with pytest.raises(tasks.PracticeConflict, match="queued"):
        store.edit_item(world.db, queued, "i1", question(), MENTOR)
    approved = world.ready()
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'approved' WHERE id = %s", (approved,)
    )
    with pytest.raises(tasks.PracticeConflict, match="approved"):
        store.edit_item(world.db, approved, "i1", question(), MENTOR)


def test_a_review_of_an_unknown_draft_is_not_found_and_of_a_queued_one_a_conflict(
    world: World,
) -> None:
    with pytest.raises(tasks.PracticeNotFound):
        store.mark_item(world.db, uuid4(), "i1", "kept", MENTOR)
    with pytest.raises(tasks.PracticeConflict):
        store.mark_item(world.db, world.draft(), "i1", "kept", MENTOR)


# --- listing and the 30-day clean-up -----------------------------------------------------------


def test_the_drafts_of_a_package_come_oldest_first_and_only_that_package(
    world: World, course: Any
) -> None:
    first, second = world.draft(), world.draft(week_slug="week-2")
    other = package(world.db, course(world.db, 43), "elsewhere")
    foreign = version(world.db, other)
    store.create_draft(
        world.db,
        package_id=other,
        package_version_id=foreign,
        week_slug="week-1",
        kind="question_set",
        max_items=3,
        requested_by=MENTOR,
    )
    listed = store.list_drafts(world.db, world.package_id)
    assert [d.id for d in listed] == [first, second]
    assert [d.week_slug for d in listed] == ["week-1", "week-2"]


def test_only_old_dropped_and_failed_drafts_are_deleted(world: World) -> None:
    old_failed = world.draft()
    store.fail_draft(world.db, old_failed)
    old_dropped = world.ready()
    for item in ("i1", "i2", "i3"):
        store.mark_item(world.db, old_dropped, item, "dropped", MENTOR)
    old_ready, old_kept = world.ready(), world.ready()
    store.mark_item(world.db, old_kept, "i1", "kept", MENTOR)
    old_approved = world.ready()
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'approved' WHERE id = %s",
        (old_approved,),
    )
    recent_failed = world.draft()
    store.fail_draft(world.db, recent_failed)
    for draft_id in (old_failed, old_dropped, old_ready, old_kept, old_approved):
        world.age(draft_id, 40)
    world.age(recent_failed, 5)

    assert store.purge_expired(world.db, 30) == 2
    left = {d.id for d in store.list_drafts(world.db, world.package_id)}
    assert left == {old_ready, old_kept, old_approved, recent_failed}


def test_a_dropped_draft_counts_from_the_day_it_was_reviewed(world: World) -> None:
    draft_id = world.ready()
    for item in ("i1", "i2", "i3"):
        store.mark_item(world.db, draft_id, item, "dropped", MENTOR)
    world.db.execute(
        "UPDATE studio.practice_draft SET created_at = now() - interval '90 days' WHERE id = %s",
        (draft_id,),
    )  # drafted long ago, reviewed just now
    assert store.purge_expired(world.db, 30) == 0


@pytest.mark.parametrize("days", [0, -1, 366])
def test_the_number_of_days_must_be_from_1_to_365(world: World, days: int) -> None:
    with pytest.raises(tasks.PracticeError, match="1 to 365"):
        store.purge_expired(world.db, days)

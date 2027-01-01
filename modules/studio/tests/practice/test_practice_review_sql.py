"""FR-S-12 (slice 3b-ii, PRD OPS-06): a mentor's keep, drop or edit is saved with its audit entry, or not at all.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py);
without it they are skipped and show nothing about the SQL. The answer is made up.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from media_storage.local import LocalStore
from test_package_store import B82
from test_practice_tasks import question
from test_studio_migration import ISS, URL, needs_database

from studio.db import PostgresPackages
from studio.package_store import Author, PackageStoreError, create_package
from studio.practice import store, tasks

pytestmark = needs_database

MENTOR = Author(iss=ISS, sub="mentor-1")
ANSWER = {"questions": [question(question=f"Question {n}?") for n in (1, 2, 3)]}
META = {
    "prompt_version": "studio_practice_question_set/v1",
    "provider": "lab",
    "model": "m-1",
}


def connect() -> Any:
    return psycopg.connect(URL, autocommit=True)


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.media = LocalStore(tmp_path / "store")
        made = create_package(db, self.media, course(db, 42), "pkg", B82, MENTOR)
        assert made.current is not None
        self.package = made
        self.packages = PostgresPackages(connect, self.media, connect)

    def ready(self, week: str = "wk-01") -> UUID:
        assert self.package.current is not None
        draft_id = store.create_draft(
            self.db,
            package_id=self.package.id,
            package_version_id=self.package.current.id,
            week_slug=week,
            kind="question_set",
            max_items=3,
            requested_by=MENTOR,
        )
        store.begin_drafting(self.db, draft_id)
        store.save_answer(self.db, draft_id, ANSWER, **META)
        return draft_id  # type: ignore[no-any-return]

    def review(self, draft_id: UUID, action: str, item: str = "i2", **more: Any) -> Any:
        return self.packages.review_practice_item(
            self.package,
            draft_id,
            item,
            action,
            more.pop("reviewer", MENTOR),
            context_id="42",
            **more,
        )

    def audit(self, action: str) -> list[Any]:
        return self.db.execute(
            "SELECT module, actor, iss, lti_context_id, object_ids FROM shared.audit_log WHERE action = %s",
            (action,),
        ).fetchall()

    def card_states(self, draft_id: UUID) -> list[str]:
        draft = store.get_draft(self.db, draft_id)
        assert draft is not None
        return [item["state"] for item in draft.card]


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


@pytest.mark.parametrize(("action", "state"), [("keep", "kept"), ("drop", "dropped")])
def test_a_choice_is_saved_and_recorded_in_the_audit_log(
    world: World, action: str, state: str
) -> None:
    draft_id = world.ready()
    after = world.review(draft_id, action)
    assert after.card[1]["state"] == state and after.reviewed_by == MENTOR
    assert world.audit(f"practice.{action}") == [
        (
            "studio",
            "mentor-1",
            ISS,
            "42",
            {
                "package_id": str(world.package.id),
                "draft_id": str(draft_id),
                "item": "i2",
                "kind": "question_set",
                "week": "wk-01",
            },
        )
    ]


def test_an_edit_is_saved_and_recorded_without_its_text(world: World) -> None:
    draft_id = world.ready()
    new = question(question="A much better question?")
    after = world.review(draft_id, "edit", content=new)
    assert after.card[1]["content"] == new and after.card[1]["state"] == "pending"
    rows = world.audit("practice.edit")
    assert len(rows) == 1 and rows[0][4]["item"] == "i2"
    assert "better" not in str(rows) and "Question" not in str(rows)


def test_a_choice_whose_audit_entry_cannot_be_written_is_not_saved(
    world: World,
) -> None:
    draft_id = world.ready()
    too_long = Author(iss=ISS, sub="s" * 300)  # longer than an audit entry allows
    with pytest.raises(PackageStoreError) as caught:
        world.review(draft_id, "keep", reviewer=too_long)
    assert caught.value.code == "audit_failed"
    assert world.card_states(draft_id) == ["pending"] * 3
    draft = store.get_draft(world.db, draft_id)
    assert draft is not None and draft.reviewed_by is None


def test_an_edit_whose_audit_entry_cannot_be_written_is_not_saved(world: World) -> None:
    draft_id = world.ready()
    with pytest.raises(PackageStoreError):
        world.review(
            draft_id,
            "edit",
            reviewer=Author(iss=ISS, sub="s" * 300),
            content=question(question="Changed?"),
        )
    draft = store.get_draft(world.db, draft_id)
    assert draft is not None and draft.card[1]["content"]["question"] == "Question 2?"


def test_a_refused_choice_writes_no_audit_entry(world: World) -> None:
    draft_id = world.ready()
    with pytest.raises(tasks.PracticeNotFound):
        world.review(draft_id, "keep", item="i9")
    with pytest.raises(tasks.PracticeNotFound):
        world.review(uuid4(), "drop")
    with pytest.raises(tasks.PracticeError):
        world.review(draft_id, "edit", content=question(question="x" * 400))
    assert world.audit("practice.keep") == [] and world.audit("practice.drop") == []
    assert world.audit("practice.edit") == []
    assert world.card_states(draft_id) == ["pending"] * 3


def test_an_edit_needs_content_and_a_keep_takes_none(world: World) -> None:
    draft_id = world.ready()
    with pytest.raises(tasks.PracticeError):
        world.review(draft_id, "edit")
    with pytest.raises(ValueError):
        world.review(draft_id, "keep", content=question())
    with pytest.raises(ValueError):
        world.review(draft_id, "approve")


def test_without_a_connection_that_can_write_nothing_is_saved(world: World) -> None:
    draft_id = world.ready()
    readonly = PostgresPackages(connect, world.media, None)
    with pytest.raises(PackageStoreError) as caught:
        readonly.review_practice_item(
            world.package, draft_id, "i1", "keep", MENTOR, context_id="42"
        )
    assert caught.value.code == "database_unavailable"
    assert world.card_states(draft_id) == ["pending"] * 3

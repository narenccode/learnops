"""FR-S-12 (slice 3b, PRD OPS-06): a request for a draft is queued with its audit entry, or not at all.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py);
without it they are skipped and show nothing about the SQL.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
import pytest
from media_storage.local import LocalStore
from test_package_store import B82
from test_studio_migration import ISS, URL, needs_database, one

from studio.db import PostgresPackages
from studio.package_store import Author, PackageStoreError, create_package

pytestmark = needs_database

AUTHOR = Author(iss=ISS, sub="user-7")


def connect() -> Any:
    return psycopg.connect(URL, autocommit=True)


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.store = LocalStore(tmp_path / "store")
        made = create_package(db, self.store, course(db, 42), "pkg", B82, AUTHOR)
        assert made.current is not None
        self.package = made
        self.packages = PostgresPackages(connect, self.store, connect)

    def ask(
        self, author: Author = AUTHOR, kind: str = "question_set", count: int = 3
    ) -> Any:
        return self.packages.request_practice_draft(
            self.package, "wk-01", kind, count, author, context_id="42"
        )

    def drafts(self) -> int:
        return int(one(self.db, "SELECT count(*) FROM studio.practice_draft"))


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


def test_a_request_queues_a_draft_of_the_current_version(world: World) -> None:
    draft_id = world.ask(count=4)
    row = world.db.execute(
        "SELECT package_id, package_version_id, week_slug, kind, max_items, state, "
        "requested_by_iss, requested_by_sub, attempts FROM studio.practice_draft WHERE id = %s",
        (draft_id,),
    ).fetchone()
    assert world.package.current is not None
    assert row == (
        world.package.id,
        world.package.current.id,
        "wk-01",
        "question_set",
        4,
        "queued",
        ISS,
        "user-7",
        0,
    )


def test_the_audit_entry_is_written_with_the_draft(world: World) -> None:
    draft_id = world.ask(kind="branching", count=5)
    rows = world.db.execute(
        "SELECT module, actor, action, iss, lti_context_id, object_ids FROM shared.audit_log "
        "WHERE action = 'practice.request'"
    ).fetchall()
    assert rows == [
        (
            "studio",
            "user-7",
            "practice.request",
            ISS,
            "42",
            {
                "package_id": str(world.package.id),
                "version": 1,
                "draft_id": str(draft_id),
                "week": "wk-01",
                "kind": "branching",
            },
        )
    ]
    assert "Week" not in str(
        rows
    )  # the week's text is never in the log, only its idnumber


def test_an_audit_entry_that_cannot_be_written_queues_nothing(world: World) -> None:
    too_long = Author(iss=ISS, sub="s" * 300)  # longer than an audit entry allows
    with pytest.raises(PackageStoreError) as caught:
        world.ask(author=too_long)
    assert caught.value.code == "audit_failed"
    assert world.drafts() == 0


def test_the_drafts_of_a_package_are_listed_and_one_is_found(world: World) -> None:
    first, second = world.ask(), world.ask(kind="drag_and_drop", count=2)
    listed = world.packages.list_practice_drafts(world.package.id)
    assert [d.id for d in listed] == [first, second]
    found = world.packages.find_practice_draft(second)
    assert found is not None and (found.kind, found.max_items) == ("drag_and_drop", 2)
    assert (
        world.packages.find_practice_draft(world.package.id) is None
    )  # not a draft id


def test_without_a_connection_that_can_write_nothing_is_queued(world: World) -> None:
    readonly = PostgresPackages(connect, world.store, None)
    with pytest.raises(PackageStoreError) as caught:
        readonly.request_practice_draft(
            world.package, "wk-01", "question_set", 3, AUTHOR, context_id="42"
        )
    assert caught.value.code == "database_unavailable"
    assert world.drafts() == 0

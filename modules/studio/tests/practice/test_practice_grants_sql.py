"""FR-S-12 (slice 3b, PRD OPS-10): the database accounts of the practice queue have only the grants the README lists.

As in test_studio_build_grants_sql.py, the README block is the source: a role is made with the earlier lists of
the README for that account plus the practice lines, the flow runs as that role, and then each practice line is
taken away in turn and the flow must fail. The web account asks for drafts and reads them; the worker's account
takes a draft, asks the model (the fake one), saves the answer, deletes an old draft and logs the call.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py);
without it the flow tests are skipped and show nothing about the SQL.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from psycopg import sql
from test_practice_queue_sql import THREE, World
from test_practice_tasks import question
from test_studio_migration import URL, needs_database, one

from studio.config import Settings
from studio.db import PostgresPackages
from studio.package_store import Author, find_package
from studio.practice import queue, store

README = Path(__file__).resolve().parents[2] / "README.md"
WEB, WORKER = "studio_app", "studio_worker"
AUTHOR = Author(iss="https://moodle.invalid", sub="user-7")


def _blocks() -> list[str]:
    return re.findall(r"```sql\n(.*?)```", README.read_text(encoding="utf-8"), re.S)


def _statements(block: str) -> list[str]:
    lines = [ln for ln in block.splitlines() if not ln.strip().startswith("--")]
    return [
        " ".join(part.split()) for part in "\n".join(lines).split(";") if part.strip()
    ]


def earlier(role: str) -> list[str]:
    """The grants an account has before the practice lines: the first README list that names it."""
    return _statements(next(b for b in _blocks() if role in b))


def practice(role: str) -> list[str]:
    """The practice lines for `role`, from the block that grants on `studio.practice_draft`."""
    block = next(b for b in _blocks() if "ON studio.practice_draft TO" in b)
    return [g for g in _statements(block) if g.endswith(role)]


class Account:
    """A role that has exactly the grants it is given, and is removed again afterwards."""

    def __init__(self, db: Any, role: str, grants: list[str]) -> None:
        self.db, self.role, self.grants = db, role, grants
        self.name = f"{role}_{secrets.token_hex(4)}"
        self.password = secrets.token_hex(12)

    def __enter__(self) -> "Account":
        self.db.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(self.name), sql.Literal(self.password)
            )
        )
        for grant in self.grants:
            self.db.execute(grant.replace(self.role, self.name))
        return self

    def __exit__(self, *exc: object) -> None:
        self.db.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(self.name)))
        self.db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(self.name)))

    @property
    def url(self) -> str:
        parts = urlsplit(URL)
        host = parts.netloc.rsplit("@", 1)[-1]
        return urlunsplit(parts._replace(netloc=f"{self.name}:{self.password}@{host}"))


def web_flow(account: Account, world: World) -> str:
    """Ask for a draft, list the package's drafts, read one, then keep, drop and edit its items: as the web service does."""

    def connect() -> Any:
        return psycopg.connect(account.url, autocommit=True)

    package = find_package(world.db, world.package_id)
    assert package is not None
    packages = PostgresPackages(connect, world.media, connect)
    draft_id = packages.request_practice_draft(
        package, "wk-01", "question_set", 3, AUTHOR, context_id="42"
    )
    listed = packages.list_practice_drafts(package.id)
    found = packages.find_practice_draft(draft_id)
    if found is None or [d.id for d in listed] != [draft_id]:
        return "the draft was not read back"
    audit = one(
        world.db,
        "SELECT count(*) FROM shared.audit_log WHERE action = 'practice.request'",
    )
    if audit != 1:
        return "no audit entry"
    # The worker's part is done as the owner: the draft is ready for review.
    store.begin_drafting(world.db, draft_id)
    store.save_answer(
        world.db,
        draft_id,
        THREE,
        prompt_version="studio_practice_question_set/v1",
        provider="lab",
        model="m-1",
    )
    for item, action in (("i1", "keep"), ("i2", "drop"), ("i3", "edit")):
        packages.review_practice_item(
            package,
            draft_id,
            item,
            action,
            AUTHOR,
            context_id="42",
            content=question(question="Edited?") if action == "edit" else None,
        )
    reviewed = store.get_draft(world.db, draft_id)
    if reviewed is None or reviewed.reviewed_by != AUTHOR:
        return "the reviewer was not recorded"
    if [i["state"] for i in reviewed.card] != ["kept", "dropped", "pending"]:
        return "the choices were not saved"
    if reviewed.card[2]["content"]["question"] != "Edited?":
        return "the edit was not saved"
    recorded = one(
        world.db,
        "SELECT count(*) FROM shared.audit_log WHERE action IN "
        "('practice.keep', 'practice.drop', 'practice.edit')",
    )
    return "ok" if recorded == 3 else "no audit entry for a review"


@contextmanager
def logging_for_real(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Outside a test run the worker logs its model calls to `shared.model_calls`; this makes it do so."""
    monkeypatch.setattr(queue, "is_test_run", lambda: False)
    queue._next_purge = 0.0
    yield


def worker_flow(account: Account, world: World, monkeypatch: pytest.MonkeyPatch) -> str:
    """Take a draft, ask the model, save the answer, delete an old failed draft, log the call."""
    drafted = world.request()
    old = world.request(week_slug="wk-99")
    world.db.execute(
        "UPDATE studio.practice_draft SET state = 'failed', created_at = now() - interval '31 days' "
        "WHERE id = %s",
        (old,),
    )
    world.answer(THREE)
    settings = Settings.from_env(
        {"STUDIO_PRACTICE_ENABLED": "true", "STUDIO_DATABASE_URL": account.url}
    )
    with logging_for_real(monkeypatch):
        with psycopg.connect(account.url, autocommit=True) as connection:
            queue.process_one(connection, world.media, settings, worker_id="worker-a")
    state = world.row(drafted)["state"]
    gone = one(
        world.db, "SELECT count(*) FROM studio.practice_draft WHERE id = %s", old
    )
    logged = one(world.db, "SELECT count(*) FROM shared.model_calls")
    if (state, gone, logged) == ("ready", 0, 1):
        return "ok"
    return f"state {state}, old drafts left {gone}, calls logged {logged}"


def run(
    role: str, world: World, grants: list[str], monkeypatch: pytest.MonkeyPatch
) -> str:
    """The flow as `role` with `grants`: `ok`, or what went wrong."""
    with Account(world.db, role, grants) as account:
        try:
            if role == WEB:
                return web_flow(account, world)
            return worker_flow(account, world, monkeypatch)
        except Exception as error:  # noqa: BLE001 - a missing grant may fail anywhere in the flow
            return type(error).__name__


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path) -> World:
    return World(db, course, tmp_path)


def test_the_readme_has_practice_grants_for_both_accounts() -> None:
    web, worker = practice(WEB), practice(WORKER)
    assert len(web) >= 2 and len(worker) >= 5
    every = web + worker
    assert all(g.upper().startswith("GRANT") for g in every)
    assert not any(
        "ALL PRIVILEGES" in g.upper() or "SUPERUSER" in g.upper() for g in every
    )


def test_the_web_account_can_insert_only_named_columns_and_the_worker_never_inserts_a_draft() -> (
    None
):
    web, worker = practice(WEB), practice(WORKER)
    inserts = [g for g in web if "INSERT" in g.upper()]
    assert (
        len(inserts) == 1 and "INSERT (" in inserts[0]
    ), "a table-wide INSERT is too much"
    drafts = [g for g in worker if "studio.practice_draft" in g]
    assert not any(
        "INSERT" in g.upper() for g in drafts
    ), "the worker never makes a draft"


def test_the_web_account_updates_only_the_review_columns() -> None:
    updates = [g for g in practice(WEB) if "UPDATE" in g.upper()]
    assert (
        len(updates) == 1 and "UPDATE (" in updates[0]
    ), "a table-wide UPDATE is too much"
    columns = {
        c.strip() for c in updates[0].split("(", 1)[1].split(")", 1)[0].split(",")
    }
    assert columns == {
        "card",
        "state",
        "reviewed_by_iss",
        "reviewed_by_sub",
        "reviewed_at",
    }


def test_the_worker_reaches_the_shared_schema_only_for_the_call_log() -> None:
    shared = [g for g in practice(WORKER) if "shared" in g]
    assert shared, "the call log needs it"
    assert all("shared.model_calls" in g or "SCHEMA shared" in g for g in shared)
    assert not any("audit_log" in g for g in shared), "the worker writes no audit entry"


@needs_database
@pytest.mark.parametrize("role", [WEB, WORKER])
def test_the_flow_works_with_only_the_documented_grants(
    world: World, role: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(role, world, earlier(role) + practice(role), monkeypatch) == "ok"


CASES = [(WEB, g) for g in practice(WEB)] + [(WORKER, g) for g in practice(WORKER)]


@needs_database
@pytest.mark.parametrize(
    ("role", "removed"), CASES, ids=[f"{r}: {g[6:70]}" for r, g in CASES]
)
def test_every_documented_practice_grant_is_needed(
    world: World, role: str, removed: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    grants = earlier(role) + [g for g in practice(role) if g != removed]
    outcome = run(role, world, grants, monkeypatch)
    assert outcome != "ok", f"the flow still works without: {removed}"

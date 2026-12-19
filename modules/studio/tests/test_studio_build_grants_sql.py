"""FR-S-06, OPS-10: the database account of the build worker has only the grants the README lists.

The worker is a separate container that may run on another host, so it gets an account of its own
(`studio_worker`) with less than the web service has: no access to `shared`, and no way to insert a
package. As in test_studio_packages_create_sql.py, the README block is the source: a role is made with
exactly those lines, a build runs as that role, and then each line is taken away in turn.

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see
test_studio_migration.py); without it they are skipped and show nothing about the SQL.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from media_storage.local import LocalStore
from psycopg import sql

from studio import builds, validations
from studio.config import Settings
from studio.package_store import Author, create_package
from test_package_store import B82
from test_studio_migration import ISS, URL, build, needs_database

README = Path(__file__).resolve().parents[1] / "README.md"
NOW = 1_797_055_097
ROLE = "studio_worker"


def documented_grants() -> list[str]:
    """The GRANT statements of the README's `sql` block for `studio_worker`, one string each."""
    blocks = re.findall(r"```sql\n(.*?)```", README.read_text(encoding="utf-8"), re.S)
    block = next((b for b in blocks if ROLE in b), "")
    lines = [ln for ln in block.splitlines() if not ln.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


class Account:
    """A role that has exactly the grants it is given, and is removed again afterwards."""

    def __init__(self, db: Any, grants: list[str]) -> None:
        self.db = db
        self.name = f"{ROLE}_{secrets.token_hex(4)}"
        self.password = secrets.token_hex(12)
        self.grants = grants

    def __enter__(self) -> "Account":
        self.db.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(self.name), sql.Literal(self.password)
            )
        )
        for grant in self.grants:
            self.db.execute(grant.replace(ROLE, self.name))
        return self

    def __exit__(self, *exc: object) -> None:
        self.db.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(self.name)))
        self.db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(self.name)))

    @property
    def url(self) -> str:
        parts = urlsplit(URL)
        host = parts.netloc.rsplit("@", 1)[-1]
        return urlunsplit(parts._replace(netloc=f"{self.name}:{self.password}@{host}"))


def build_as(account: Account, db: Any, course: Any, tmp_path: Path) -> str:
    """Store a package as the owner, queue a build, run the worker's two jobs as the account: the
    build's state, or the validation's when that did not finish."""
    store = LocalStore(tmp_path / "store")
    made = create_package(
        db, store, course(db, 42), "pkg", B82, Author(iss=ISS, sub="mentor-1")
    )
    assert made.current is not None
    build_id = build(db, made.current.id)
    with psycopg.connect(account.url, autocommit=True) as connection:
        validations.process_one(
            connection, store, Settings.from_env({}), worker_id="worker-a"
        )
        builds.process_one(
            connection,
            store,
            Settings.from_env({}),
            worker_id="worker-a",
            now=lambda: NOW,
        )
    row = db.execute(
        "SELECT b.state, v.validation_state FROM studio.build b "
        "JOIN studio.package_version v ON v.id = b.package_version_id WHERE b.id = %s",
        (build_id,),
    ).fetchone()
    assert row is not None
    return str(row[0]) if row[1] == "done" else f"validation {row[1]}"


def test_the_readme_has_a_block_of_worker_grants() -> None:
    grants = documented_grants()
    assert len(grants) >= 3
    assert all(g.upper().startswith("GRANT") and ROLE in g for g in grants)
    assert not any(
        "ALL PRIVILEGES" in g.upper() or "SUPERUSER" in g.upper() for g in grants
    )
    assert not any(
        "shared" in g for g in grants
    ), "the worker has no business in the shared schema"
    assert not any(
        "INSERT" in g.upper() for g in grants
    ), "the worker never creates a row"


@needs_database
def test_a_build_runs_with_only_the_documented_grants(
    db: Any, course: Any, tmp_path: Path
) -> None:
    with Account(db, documented_grants()) as account:
        assert build_as(account, db, course, tmp_path) == "generated"


@needs_database
# One case per grant the README lists, so no case is skipped (a skip fails the database job of CI, OPS-07).
@pytest.mark.parametrize("left_out", range(len(documented_grants())))
def test_every_documented_worker_grant_is_needed(
    db: Any, course: Any, tmp_path: Path, left_out: int
) -> None:
    """Without any one of the grants the build cannot run, so the README lists the minimum."""
    grants = documented_grants()
    with Account(db, grants[:left_out] + grants[left_out + 1 :]) as account:
        try:
            outcome = build_as(account, db, course, tmp_path)
        except psycopg.errors.InsufficientPrivilege:
            return
        assert outcome != "generated", grants[left_out]

"""FR-S-02, SEC-02, OPS-06: creating a package against PostgreSQL 16 and the storage folder (design section 6).

These run only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see test_studio_migration.py).
They show what the fakes in test_studio_packages_create.py cannot: that the package, its first version and
its audit entry are one transaction, that a failed audit entry leaves nothing behind (no row and no file),
and that reading through the same service still sees what was written. Test data only.
"""

from __future__ import annotations

import io
import logging
import re
import secrets
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import psycopg
import pytest
from psycopg import sql
from fastapi.testclient import TestClient
from media_storage.local import LocalStore
from test_package_store import folder
from test_studio_migration import ISS, URL, needs_database

from studio import messages
from studio.auth import SESSION_COOKIE, AccessRefused, Principal
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Author, PackageStoreError, create_package
from studio.package_zip import export_zip
from studio.web import create_app

BASE_URL = "https://gateway.example.test"
CSRF = secrets.token_hex(16)  # made up for each run
HEADERS = {"X-LearnOps-CSRF": CSRF, "Origin": BASE_URL}
LONG_SUB = "s" * 300  # longer than an audit entry allows


class Sessions:
    def __init__(self) -> None:
        self.people = {
            "mentor-a": Principal(
                iss=ISS,
                sub="user-7",
                role="mentor",
                context_id="42",
                context_title=None,
                csrf_token=CSRF,
            ),
            "long-sub": Principal(
                iss=ISS,
                sub=LONG_SUB,
                role="mentor",
                context_id="42",
                context_title=None,
                csrf_token=CSRF,
            ),
        }

    def session(self, cookie: str) -> Principal:
        if cookie not in self.people:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        return self.people[cookie]


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


class World:
    def __init__(self, db: Any, course: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.root = tmp_path / "store"
        self.link = course(db, 42)
        settings = Settings.from_env(
            {
                "STUDIO_DATABASE_URL": URL,
                "STUDIO_STORAGE_ROOT": str(self.root),
                "GATEWAY_BASE_URL": BASE_URL,
            }
        )
        self.client = TestClient(
            create_app(settings, sessions=Sessions()), raise_server_exceptions=False
        )

    def zip_of(self, name: str = "src", change: str = "") -> bytes:
        archive = self.tmp_path / f"{name}.zip"
        export_zip(folder(self.tmp_path, name, change), archive)
        return archive.read_bytes()

    def post(self, who: str, slug: str, body: bytes) -> Any:
        self.client.cookies.set(SESSION_COOKIE, who)
        return self.client.post(
            f"/api/packages?slug={slug}", content=body, headers=HEADERS
        )

    def stored_zips(self) -> list[Path]:
        return sorted(self.root.rglob("*.zip")) if self.root.exists() else []


@pytest.fixture
def world(db: Any, course: Any, tmp_path: Path, log_stream: io.StringIO) -> World:
    return World(db, course, tmp_path)


def count(db: Any, table: str) -> int:
    row = db.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 - a fixed name
    assert row is not None
    return int(row[0])


def names(content: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(content)) as handle:
        return sorted(handle.namelist())


@needs_database
def test_a_created_package_is_listed_and_its_zip_comes_back(world: World) -> None:
    body = world.zip_of()
    response = world.post("mentor-a", "build-ai", body)
    assert response.status_code == 201
    created = response.json()
    assert created["slug"] == "build-ai" and created["current"]["number"] == 1

    listed = world.client.get("/api/packages").json()["packages"]
    assert [p["id"] for p in listed] == [created["id"]]
    exported = world.client.get(f"/api/packages/{created['id']}/export")
    assert exported.status_code == 200
    assert names(exported.content) == names(body)
    assert count(world.db, "studio.package") == 1
    assert count(world.db, "studio.package_version") == 1
    assert len(world.stored_zips()) == 1


@needs_database
def test_the_audit_entry_is_written_with_the_package(world: World) -> None:
    created = world.post("mentor-a", "build-ai", world.zip_of()).json()
    rows = world.db.execute(
        "SELECT module, actor, action, iss, lti_context_id, object_ids FROM shared.audit_log"
    ).fetchall()
    assert len(rows) == 1
    module, actor, action, iss, context_id, object_ids = rows[0]
    assert (module, actor, action, iss, context_id) == (
        "studio",
        "user-7",
        "package.create",
        ISS,
        "42",
    )
    assert object_ids == {"package_id": created["id"], "version": 1}


@needs_database
def test_a_slug_that_is_taken_is_a_409_and_adds_nothing(world: World) -> None:
    assert world.post("mentor-a", "build-ai", world.zip_of()).status_code == 201
    again = world.post("mentor-a", "build-ai", world.zip_of("other", "changed"))
    assert again.status_code == 409
    assert again.json()["error"] == "slug_taken"
    assert count(world.db, "studio.package") == 1
    assert count(world.db, "studio.package_version") == 1
    assert count(world.db, "shared.audit_log") == 1  # the failed one wrote none
    assert len(world.stored_zips()) == 1  # and its file was removed again


@needs_database
def test_an_audit_entry_that_cannot_be_written_stores_nothing(world: World) -> None:
    response = world.post("long-sub", "build-ai", world.zip_of())
    assert response.status_code == 503
    assert response.json()["error"] == "audit_failed"
    assert LONG_SUB not in response.text
    assert count(world.db, "studio.package") == 0
    assert count(world.db, "studio.package_version") == 0
    assert count(world.db, "shared.audit_log") == 0
    assert world.stored_zips() == []  # the file made before the transaction is removed


@needs_database
def test_the_same_zip_twice_under_two_slugs_makes_two_packages(world: World) -> None:
    body = world.zip_of()
    assert world.post("mentor-a", "one", body).status_code == 201
    assert world.post("mentor-a", "two", body).status_code == 201
    assert count(world.db, "studio.package") == 2
    assert count(world.db, "shared.audit_log") == 2


# --- the hook of the store: what the route uses --------------------------------------------------


@needs_database
def test_the_hook_runs_inside_the_transaction_with_the_new_package(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    seen: list[tuple[UUID, int, int]] = []

    def hook(connection: Any, package_id: UUID, number: int) -> None:
        row = connection.execute("SELECT count(*) FROM studio.package").fetchone()
        seen.append(
            (package_id, number, int(row[0]))
        )  # the row is already visible here

    package = create_package(
        db,
        store,
        link,
        "hooked",
        folder(tmp_path),
        Author(iss=ISS, sub="u"),
        before_commit=hook,
    )
    assert seen == [(package.id, 1, 1)]


@needs_database
def test_a_hook_that_refuses_rolls_back_and_removes_the_file(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")

    def refuse(connection: Any, package_id: UUID, number: int) -> None:
        raise PackageStoreError("audit_failed", messages.STORE_AUDIT_FAILED)

    with pytest.raises(PackageStoreError) as caught:
        create_package(
            db,
            store,
            link,
            "hooked",
            folder(tmp_path),
            Author(iss=ISS, sub="u"),
            before_commit=refuse,
        )
    assert caught.value.code == "audit_failed"
    assert count(db, "studio.package") == 0
    assert count(db, "studio.package_version") == 0
    assert list((tmp_path / "store").rglob("*.zip")) == []


@needs_database
def test_a_hook_that_fails_with_a_database_error_is_a_database_unavailable(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")

    def broken(connection: Any, package_id: UUID, number: int) -> None:
        connection.execute("SELECT * FROM studio.no_such_table")

    with pytest.raises(PackageStoreError) as caught:
        create_package(
            db,
            store,
            link,
            "hooked",
            folder(tmp_path),
            Author(iss=ISS, sub="u"),
            before_commit=broken,
        )
    assert caught.value.code == "database_unavailable"
    assert count(db, "studio.package") == 0
    # Review of #462: the same gap as in save_version. The file is written before the transaction.
    assert list((tmp_path / "store").rglob("*.zip")) == []


class CommitLost:
    """A connection whose COMMIT is carried out, and then reports a lost connection (outcome unknown)."""

    def __init__(self, real: Any) -> None:
        self._real = real

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def transaction(self) -> Any:
        real = self._real.transaction()

        class Lost:
            def __enter__(self) -> Any:
                return real.__enter__()

            def __exit__(self, *details: Any) -> None:
                real.__exit__(*details)
                if details[0] is None:
                    raise psycopg.OperationalError("connection lost while committing")

        return Lost()


@needs_database
def test_an_error_while_committing_keeps_the_file_the_new_package_may_need(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = UUID(str(course(db, 7)))
    store = LocalStore(tmp_path / "store")
    with pytest.raises(PackageStoreError) as caught:
        create_package(
            CommitLost(db),  # type: ignore[arg-type]
            store,
            link,
            "lost",
            folder(tmp_path),
            Author(iss=ISS, sub="u"),
        )
    assert caught.value.code == "database_unavailable"
    assert count(db, "studio.package") == 1  # it did commit
    assert (
        len(list((tmp_path / "store").rglob("*.zip"))) == 1
    )  # and its file is still there


# --- a slug the table's index cannot hold (review of #432: B1 gives the slug no length) --------------------


@needs_database
def test_a_slug_too_long_for_the_index_is_a_400_and_stores_nothing(
    world: World,
) -> None:
    # Random hex does not compress, so the unique index on (course, slug) cannot hold it.
    slug = secrets.token_hex(2500)
    response = world.post("mentor-a", slug, world.zip_of())
    assert response.status_code == 400
    assert response.json()["error"] == "bad_slug"
    assert count(world.db, "studio.package") == 0
    assert count(world.db, "shared.audit_log") == 0
    assert world.stored_zips() == []


@needs_database
def test_a_long_slug_the_index_can_hold_is_stored(world: World) -> None:
    slug = "a" * 300
    response = world.post("mentor-a", slug, world.zip_of())
    assert response.status_code == 201
    assert response.json()["slug"] == slug


# --- the database account (review of #432): only the grants the README lists ------------------------------

README = Path(__file__).resolve().parents[1] / "README.md"


def documented_grants() -> list[str]:
    """The GRANT statements of the README's `sql` block, one string each, for the role `studio_app`."""
    blocks = re.findall(r"```sql\n(.*?)```", README.read_text(encoding="utf-8"), re.S)
    block = next((b for b in blocks if "GRANT" in b), "")
    lines = [ln for ln in block.splitlines() if not ln.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


class Account:
    """A role that has exactly the grants it is given, and is removed again afterwards."""

    def __init__(self, db: Any, grants: list[str]) -> None:
        self.db = db
        self.name = f"studio_app_{secrets.token_hex(4)}"
        self.password = secrets.token_hex(12)
        self.grants = grants

    def __enter__(self) -> "Account":
        self.db.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(self.name), sql.Literal(self.password)
            )
        )
        for grant in self.grants:
            self.db.execute(grant.replace("studio_app", self.name))
        return self

    def __exit__(self, *exc: object) -> None:
        self.db.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(self.name)))
        self.db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(self.name)))

    @property
    def url(self) -> str:
        parts = urlsplit(URL)
        host = parts.netloc.rsplit("@", 1)[-1]
        return urlunsplit(parts._replace(netloc=f"{self.name}:{self.password}@{host}"))


FLOW_OK = [201, 200, 200, 201, 200, 200, 202, 200]


def flow_with(account: Account, tmp_path: Path, zip_bytes: bytes) -> list[int]:
    """Create, list, export, ask for a build, read it and list the builds as the account; the status of
    each step (the build steps are 0 when the package could not be created)."""
    settings = Settings.from_env(
        {
            "STUDIO_DATABASE_URL": account.url,
            "STUDIO_STORAGE_ROOT": str(tmp_path / "store"),
            "GATEWAY_BASE_URL": BASE_URL,
        }
    )
    client = TestClient(
        create_app(settings, sessions=Sessions()), raise_server_exceptions=False
    )
    client.cookies.set(SESSION_COOKIE, "mentor-a")
    created = client.post(
        "/api/packages?slug=build-ai", content=zip_bytes, headers=HEADERS
    )
    listed = client.get("/api/packages")
    if created.status_code != 201:
        return [created.status_code, listed.status_code, 0, 0, 0, 0, 0, 0]
    package_id = created.json()["id"]
    exported = client.get(f"/api/packages/{package_id}/export")
    asked = client.post(
        f"/api/packages/{package_id}/builds",
        content=b'{"mode": "full"}',
        headers={**HEADERS, "Content-Type": "application/json"},
    )
    if asked.status_code != 201:
        return [
            201,
            listed.status_code,
            exported.status_code,
            asked.status_code,
            0,
            0,
            0,
            0,
        ]
    read = client.get(f"/api/builds/{asked.json()['id']}")
    builds = client.get(f"/api/packages/{package_id}/builds")
    queued = client.post("/api/imports", content=b"a backup", headers=HEADERS)
    import_read = 0
    if queued.status_code == 202:
        import_read = client.get(f"/api/imports/{queued.json()['id']}").status_code
    return [
        created.status_code,
        listed.status_code,
        exported.status_code,
        asked.status_code,
        read.status_code,
        builds.status_code,
        queued.status_code,
        import_read,
    ]


def test_the_readme_has_a_block_of_grants() -> None:
    grants = documented_grants()
    assert len(grants) >= 5
    assert all(g.upper().startswith("GRANT") and "studio_app" in g for g in grants)
    assert not any(
        "ALL PRIVILEGES" in g.upper() or "SUPERUSER" in g.upper() for g in grants
    )


@needs_database
def test_the_create_flow_works_with_only_the_documented_grants(
    db: Any, course: Any, tmp_path: Path, log_stream: io.StringIO
) -> None:
    course(db, 42)
    archive = tmp_path / "src.zip"
    export_zip(folder(tmp_path, "src"), archive)
    with Account(db, documented_grants()) as account:
        assert flow_with(account, tmp_path, archive.read_bytes()) == FLOW_OK
    assert count(db, "studio.package") == 1
    assert count(db, "studio.build") == 1
    assert (
        count(db, "shared.audit_log") == 3
    )  # package.create, build.request, import.request


@needs_database
# One case per grant the README lists, so adding or removing a grant needs no change here and no case
# is skipped (a skip fails the database job of CI, OPS-07).
@pytest.mark.parametrize("left_out", range(len(documented_grants())))
def test_every_documented_grant_is_needed(
    db: Any, course: Any, tmp_path: Path, log_stream: io.StringIO, left_out: int
) -> None:
    """Without any one of the grants the flow fails, so the README lists the minimum and not more."""
    grants = documented_grants()
    course(db, 42)
    archive = tmp_path / "src.zip"
    export_zip(folder(tmp_path, "src"), archive)
    with Account(db, grants[:left_out] + grants[left_out + 1 :]) as account:
        assert flow_with(account, tmp_path, archive.read_bytes()) != FLOW_OK, grants[
            left_out
        ]

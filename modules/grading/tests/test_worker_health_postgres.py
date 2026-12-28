"""The worker containers' health check on PostgreSQL 16 (PRD OPS-03).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
shared and grading migrations are applied with the shared runner's discovery and reverted at the end.
"""

from __future__ import annotations

import io
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from grading import worker_health

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def _migrations() -> list[Any]:
    from db_migrate.discovery import discover

    found = discover(ROOT)
    return [m for m in found if m.area == "shared"] + [
        m for m in found if m.area == "grading"
    ]


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")  # the migration runner makes it
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        yield conn
        conn.execute("DELETE FROM grading.worker_heartbeat")
        for migration in reversed(_migrations()):
            with conn.transaction():
                conn.execute(migration.down_sql)
        conn.execute("DROP SCHEMA shared")


def beat(db: Any, worker: str, host: str, seconds_ago: int) -> None:
    db.execute(
        "INSERT INTO grading.worker_heartbeat (worker, host, last_seen) "
        "VALUES (%s, %s, now() - make_interval(secs => %s))",
        (worker, host, seconds_ago),
    )


def health(kind: str, host: str) -> int:
    return worker_health.main(
        [kind], env={"GRADING_DATABASE_URL": URL}, host=host, out=io.StringIO()
    )


def test_only_this_hosts_recent_heartbeat_of_this_kind_counts(database: Any) -> None:
    database.execute("DELETE FROM grading.worker_heartbeat")
    beat(database, "fetch", "other-container", 5)  # another fetch worker, recent
    beat(database, "write", "fetch-1", 5)  # this container's name, another kind
    beat(database, "fetch", "fetch-1", 300)  # this one, too old
    assert health("fetch", "fetch-1") == 1
    database.execute(
        "UPDATE grading.worker_heartbeat SET last_seen = now() "
        "WHERE worker = 'fetch' AND host = 'fetch-1'"
    )
    assert health("fetch", "fetch-1") == 0
    assert health("http_check", "fetch-1") == 1


def test_the_check_changes_nothing(database: Any) -> None:
    database.execute("DELETE FROM grading.worker_heartbeat")
    beat(database, "write", "write-1", 5)
    before = database.execute(
        "SELECT worker, host, last_seen FROM grading.worker_heartbeat"
    ).fetchall()
    assert health("write", "write-1") == 0
    after = database.execute(
        "SELECT worker, host, last_seen FROM grading.worker_heartbeat"
    ).fetchall()
    assert after == before

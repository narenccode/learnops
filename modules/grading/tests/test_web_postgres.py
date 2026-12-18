"""/health's heartbeat count on PostgreSQL 16 (PRD OPS-03; design §6.1).

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. The
grading migrations are applied with the shared runner's discovery and reverted at the end.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from grading.web.health import RECENT_S, PostgresHeartbeats

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    from db_migrate.discovery import discover

    migrations = [m for m in discover(ROOT) if m.area == "grading"]
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        for migration in migrations:
            conn.execute(migration.up_sql)
        yield conn
        for migration in reversed(migrations):
            conn.execute(migration.down_sql)


def test_only_workers_seen_within_the_window_are_counted(database: Any) -> None:
    database.execute(
        "INSERT INTO grading.worker_heartbeat (worker, host, last_seen) VALUES "
        "('fetch', 'tools-1', now()), "
        "('http_check', 'tools-1', now() - interval '30 seconds'), "
        "('draft', 'tools-1', now() - interval '1 hour')"
    )
    assert PostgresHeartbeats(URL, 5.0).recent_workers(RECENT_S) == 2

"""The PostgreSQL session store. The last test needs an empty, throwaway PostgreSQL 16 database in
TEST_DATABASE_URL and is skipped without it. Test data only."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import pytest

from db_migrate.discovery import discover
from db_migrate.postgres import open_store
from db_migrate.runner import down, up
from lti.gateway import messages
from lti.gateway.app import SESSION_COOKIE, create_app
from lti.gateway.config import config_from_env
from lti.gateway.pg_sessions import PostgresSessionStore
from lti.gateway.routing import Tool
from lti.gateway.sessions import (
    IDLE_LIMIT_SECONDS,
    InMemorySessionStore,
    SessionRefused,
    SessionStoreUnavailable,
)
from lti.gateway.tests.test_gateway import (
    ENV,
    LAB_SETTING,
    Clock,
    FakeVerifier,
    mentor_launch,
)
from lti.gateway.tests.test_gateway import launch as launch_tool
from lti.gateway.verifier import LaunchResult

URL = os.environ.get("TEST_DATABASE_URL", "")
DATABASE_ENV = {
    **{k: v for k, v in ENV.items() if k != LAB_SETTING},
    "GATEWAY_DATABASE_URL": "postgresql://learnops:test-only-password@db.invalid:5432/learnops",
}


class Recorder:
    """Stands in for psycopg: records what would be sent."""

    description = None

    def __init__(self) -> None:
        self.sent: list[tuple[str, tuple[Any, ...]]] = []

    def __call__(self, url: str, **_: Any) -> Recorder:
        return self

    def __enter__(self) -> Recorder:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...]) -> Recorder:
        self.sent.append((sql, params))
        return self


def test_what_is_stored_has_no_token_name_or_email() -> None:
    database = Recorder()
    launch = LaunchResult.model_validate(mentor_launch())
    token = PostgresSessionStore("unused", connect=database).create(launch, Tool.VIDEO)
    everything = repr(
        [(sql, [getattr(p, "obj", p) for p in params]) for sql, params in database.sent]
    )
    assert token not in everything
    assert "Test Mentor" not in everything and "test.mentor" not in everything
    assert launch.sub in everything


def test_a_database_url_needs_no_lab_setting_and_is_not_printed() -> None:
    config = config_from_env(DATABASE_ENV)
    assert "test-only-password" not in repr(config)
    create_app(config)  # starts without the lab setting


def test_a_database_failure_is_a_503_that_shows_no_address() -> None:
    import psycopg
    from fastapi.testclient import TestClient

    def broken(url: str, **_: Any) -> Any:
        raise psycopg.OperationalError(f"could not connect to {url}")

    store = PostgresSessionStore(
        "postgresql://u:secret-value@db.invalid/x", connect=broken
    )
    with pytest.raises(SessionStoreUnavailable):
        store.use("abc")
    client = TestClient(
        create_app(config_from_env(ENV), store=store), base_url="https://gateway.test"
    )
    client.cookies.set(SESSION_COOKIE, "abc")
    response = client.get("/lti/session")
    assert response.status_code == 503
    assert response.json() == {
        "error": "session_store_unavailable",
        "message": messages.STORE_DOWN,
    }


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set: SQL not tested")
def test_on_postgresql_a_session_survives_a_restart_and_ends() -> None:
    import psycopg

    migrations = [
        m for m in discover(Path(__file__).resolve().parents[4]) if m.area == "shared"
    ]
    with open_store(URL, write=True) as schema:
        assert (
            not schema.applied()
        ), "TEST_DATABASE_URL must be an empty, throwaway database"
        up(schema, migrations)
    try:
        clock = Clock()
        launch = LaunchResult.model_validate(mentor_launch())
        token = PostgresSessionStore(URL, clock).create(launch, Tool.VIDEO)
        restarted = PostgresSessionStore(URL, clock)
        clock.now += IDLE_LIMIT_SECONDS - 100
        assert restarted.use(token).launch.sub == launch.sub
        # allowed only because that use renewed it: this is nearly two limits after `create`
        clock.now += IDLE_LIMIT_SECONDS - 100
        assert restarted.use(token).launch.sub == launch.sub
        clock.now += IDLE_LIMIT_SECONDS + 1
        with pytest.raises(SessionRefused):
            restarted.use(token)
        second = restarted.create(launch, Tool.GRADING)
        restarted.end(second)
        with pytest.raises(SessionRefused):
            restarted.use(second)
        # the refused, idle session is still a row until the next `create` removes it
        restarted.create(launch, Tool.VIDEO)
        with psycopg.connect(URL) as connection:
            count = connection.execute("SELECT count(*) FROM shared.lti_session")
            assert count.fetchone() == (1,)
    finally:
        with open_store(URL, write=True) as schema:
            while down(schema, migrations, "shared") is not None:
                pass
        # the runner keeps its own table: drop it so that later tests find an empty database
        with psycopg.connect(URL, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS shared.schema_migration")
            connection.execute("DROP SCHEMA IF EXISTS shared")


def test_a_slow_database_does_not_stall_other_requests_during_a_launch() -> None:
    from fastapi.testclient import TestClient

    other_request_answered = threading.Event()
    seen: list[bool] = []

    class SlowStore(InMemorySessionStore):
        def create(self, launch: LaunchResult, tool: Tool) -> str:
            seen.append(other_request_answered.wait(timeout=5))
            return super().create(launch, tool)

    app = create_app(config_from_env(ENV), verifier=FakeVerifier(), store=SlowStore())
    with TestClient(
        app, base_url="https://gateway.test", follow_redirects=False
    ) as client:  # one event loop for every request
        launching = threading.Thread(target=launch_tool, args=(client, "video"))
        launching.start()
        assert client.get("/health").status_code == 200
        other_request_answered.set()
        launching.join(timeout=10)
    assert seen == [True]

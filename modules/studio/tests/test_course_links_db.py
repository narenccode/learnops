"""FR-S-10, SEC-02: the lookup of `shared.course_link` that the per-course check uses.

Most tests use a fake connection, so they run everywhere. The last group runs the real SQL and only
runs when TEST_DATABASE_URL names an empty PostgreSQL 16 database; without it those tests are skipped
and show nothing about the SQL (NOT VERIFIED against PostgreSQL).
"""

import io
import json
import logging
import os
import secrets
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from studio.auth import AccessRefused
from studio.config import ConfigError, Settings
from studio.course_access import CourseLink, CourseLinks
from studio.db import PostgresCourseLinks, course_links_of, read_only_connection
from studio.logs import configure_logging
from studio.web import create_app

ISS = "https://moodle.example.test"
# Made up for each run, so no password is written in the repository; the tests check it never leaks.
PASSWORD = secrets.token_hex(12)
URL = f"postgresql://studio:{PASSWORD}@db.example.test:5432/learnops"
LINK_ID = "0b5f2c1e-0000-4000-8000-000000000001"


class FakeCursor:
    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._row


class FakeConnection:
    def __init__(
        self, row: tuple[Any, ...] | None = None, error: Exception | None = None
    ) -> None:
        self.row, self.error = row, error
        self.executed: list[tuple[str, tuple[Any, ...]]] = []

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...]) -> FakeCursor:
        self.executed.append((sql, params))
        if self.error:
            raise self.error
        return FakeCursor(self.row)


def links_with(connection: FakeConnection | Exception) -> PostgresCourseLinks:
    def connect() -> Any:
        if isinstance(connection, Exception):
            raise connection
        return connection

    return PostgresCourseLinks(connect)


# --- the lookup, with a fake connection -------------------------------------------------------------


def test_a_course_with_a_link_is_found() -> None:
    found = links_with(FakeConnection(row=(LINK_ID,))).find(ISS, "42")
    assert found == CourseLink(id=LINK_ID)


def test_the_id_is_handed_on_as_text() -> None:
    value = uuid.UUID(LINK_ID)
    found = links_with(FakeConnection(row=(value,))).find(ISS, "42")
    assert found == CourseLink(id=str(value))


def test_a_course_without_a_link_is_not_found() -> None:
    assert links_with(FakeConnection(row=None)).find(ISS, "42") is None


def test_the_values_are_parameters_and_never_part_of_the_sql() -> None:
    connection = FakeConnection(row=None)
    evil = "x'; DROP TABLE shared.course_link; --"
    links_with(connection).find(evil, "42' OR '1'='1")
    ((sql, params),) = connection.executed
    assert params == (evil, "42' OR '1'='1")
    assert "DROP" not in sql and "OR '1'" not in sql
    assert sql.count("%s") == 2


def test_the_query_only_reads_and_uses_the_issuer_and_the_context() -> None:
    connection = FakeConnection(row=None)
    links_with(connection).find(ISS, "42")
    ((sql, _),) = connection.executed
    normalised = " ".join(sql.split()).lower()
    assert normalised.startswith("select ")
    assert "from shared.course_link" in normalised
    assert "iss = %s" in normalised and "lti_context_id = %s" in normalised
    for word in ("insert", "update", "delete", "drop", "alter"):
        assert word not in normalised


FAILURES = [
    psycopg.OperationalError(f"connection to {URL} refused"),
    psycopg.errors.UndefinedTable("relation shared.course_link does not exist"),
    TimeoutError("timed out"),
    OSError("network is unreachable"),
]


@pytest.mark.parametrize("failure", FAILURES)
@pytest.mark.parametrize("when", ["connecting", "querying"])
def test_a_database_that_fails_is_a_503_and_never_an_answer(
    failure: Exception, when: str
) -> None:
    connection = failure if when == "connecting" else FakeConnection(error=failure)
    with pytest.raises(AccessRefused) as caught:
        links_with(connection).find(ISS, "42")
    assert (caught.value.status, caught.value.code) == (503, "database_unavailable")
    assert PASSWORD not in caught.value.message
    assert str(failure) not in caught.value.message


@pytest.mark.parametrize("row", [(None,), ("",), ((),), ()])
def test_an_answer_that_is_not_an_id_is_a_503(row: tuple[Any, ...]) -> None:
    with pytest.raises(AccessRefused) as caught:
        links_with(FakeConnection(row=row)).find(ISS, "42")
    assert caught.value.code == "database_unavailable"


def test_the_postgres_lookup_is_a_course_links() -> None:
    lookup: CourseLinks = links_with(FakeConnection(row=None))
    assert lookup.find(ISS, "1") is None


# --- settings ---------------------------------------------------------------------------------------


def test_the_database_settings_default_to_not_set() -> None:
    settings = Settings.from_env({})
    assert settings.database_url is None
    assert settings.database_timeout_seconds == 5.0


def test_the_database_address_is_read() -> None:
    settings = Settings.from_env(
        {"STUDIO_DATABASE_URL": f" {URL} ", "STUDIO_DATABASE_TIMEOUT_SECONDS": "2"}
    )
    assert settings.database_url == URL
    assert settings.database_timeout_seconds == 2.0


def test_the_database_address_never_shows_in_repr_or_str() -> None:
    settings = Settings.from_env({"STUDIO_DATABASE_URL": URL})
    assert PASSWORD not in repr(settings)
    assert PASSWORD not in str(settings)


@pytest.mark.parametrize(
    "scheme", ["mysql://", "http://", "postgresql:", "postgres:/", "", "Postgresql://"]
)
def test_a_database_address_that_is_not_postgresql_is_refused_without_repeating_it(
    scheme: str,
) -> None:
    value = f"{scheme}u:{PASSWORD}@h/db"
    with pytest.raises(ConfigError) as caught:
        Settings.from_env({"STUDIO_DATABASE_URL": value})
    text = str(caught.value)
    assert "STUDIO_DATABASE_URL" in text
    assert PASSWORD not in text  # the address can hold a password


def test_an_address_with_nothing_after_the_scheme_is_refused() -> None:
    for value in ("postgresql://", "postgres://"):
        with pytest.raises(ConfigError):
            Settings.from_env({"STUDIO_DATABASE_URL": value})


# --- the web service ---------------------------------------------------------------------------------


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


def app_with(settings: Settings, links: CourseLinks | None = None) -> TestClient:
    app: FastAPI = create_app(settings, course_links=links)

    @app.get("/test/links")
    def probe(found: CourseLinks = Depends(course_links_of)) -> dict[str, bool]:
        return {"found": found.find(ISS, "42") is not None}

    return TestClient(app, raise_server_exceptions=False)


def test_without_a_database_address_a_route_that_needs_the_database_is_a_503(
    log_stream: io.StringIO,
) -> None:
    response = app_with(Settings.from_env({})).get("/test/links")
    assert response.status_code == 503
    assert response.json()["error"] == "database_not_configured"
    assert "STUDIO_DATABASE_URL" in response.json()["message"]


def test_a_database_address_wires_the_postgres_lookup(log_stream: io.StringIO) -> None:
    settings = Settings.from_env(
        {"STUDIO_DATABASE_URL": URL, "STUDIO_DATABASE_TIMEOUT_SECONDS": "1"}
    )
    # Nothing listens at db.example.test, so the lookup fails, and the failure is a plain 503.
    response = app_with(settings).get("/test/links")
    assert response.status_code == 503
    assert response.json()["error"] == "database_unavailable"
    assert PASSWORD not in response.text
    assert PASSWORD not in log_stream.getvalue()


def test_the_health_route_needs_no_database(log_stream: io.StringIO) -> None:
    client = app_with(Settings.from_env({"STUDIO_DATABASE_URL": URL}))
    assert client.get("/health").status_code == 200


def test_an_injected_lookup_is_used(log_stream: io.StringIO) -> None:
    client = app_with(Settings.from_env({}), links_with(FakeConnection((LINK_ID,))))
    assert client.get("/test/links").json() == {"found": True}


def test_the_service_logs_no_database_address(log_stream: io.StringIO) -> None:
    settings = Settings.from_env(
        {"STUDIO_DATABASE_URL": URL, "STUDIO_DATABASE_TIMEOUT_SECONDS": "1"}
    )
    app_with(settings).get("/test/links")
    lines = [json.loads(x) for x in log_stream.getvalue().splitlines() if x]
    assert all(PASSWORD not in json.dumps(line) for line in lines)


# --- the real SQL (needs TEST_DATABASE_URL: an empty PostgreSQL 16 database) ------------------------

REPO = Path(__file__).resolve().parents[3]
TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
needs_database = pytest.mark.skipif(
    not TEST_URL, reason="TEST_DATABASE_URL is not set: SQL not tested"
)


@pytest.fixture
def database() -> Iterator[Any]:
    from db_migrate.discovery import discover
    from db_migrate.postgres import open_store
    from db_migrate.runner import down, up
    from db_migrate.tests.test_postgres import require_empty

    migrations = [m for m in discover(REPO) if m.area in ("shared", "studio")]
    with psycopg.connect(TEST_URL, autocommit=True) as connection:
        require_empty(connection)  # a database that is not empty is never touched
        try:
            with open_store(TEST_URL, write=True) as store:
                up(store, migrations)
            yield connection
        finally:
            with open_store(TEST_URL, write=True) as store:
                for area in ("studio", "shared"):
                    while down(store, migrations, area) is not None:
                        pass
            connection.execute("DROP TABLE IF EXISTS shared.schema_migration")
            connection.execute("DROP SCHEMA IF EXISTS shared")


def insert_course(connection: Any, iss: str, number: int) -> str:
    row = connection.execute(
        "INSERT INTO shared.course_link (iss, lti_context_id, site_id, moodle_course_id) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (iss, str(number), f"site-{iss}", number),
    ).fetchone()
    return str(row[0])


@needs_database
def test_the_real_sql_finds_the_row_by_issuer_and_context(database: Any) -> None:
    mine = insert_course(database, ISS, 42)
    other = insert_course(database, "https://other.example.test", 42)
    lookup = PostgresCourseLinks(
        lambda: read_only_connection(TEST_URL, timeout_seconds=5.0)
    )
    assert lookup.find(ISS, "42") == CourseLink(id=mine)
    assert lookup.find("https://other.example.test", "42") == CourseLink(id=other)
    assert lookup.find(ISS, "43") is None
    assert lookup.find(ISS.upper(), "42") is None  # the issuer is compared as written


@needs_database
def test_the_real_connection_cannot_write(database: Any) -> None:
    insert_course(database, ISS, 42)
    with read_only_connection(TEST_URL, timeout_seconds=5.0) as connection:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            connection.execute("DELETE FROM shared.course_link")
    row = database.execute("SELECT count(*) FROM shared.course_link").fetchone()
    assert row is not None and row[0] == 1

"""FR-S-02, FR-S-10, SEC-02: reading stored packages over HTTP (design section 6).

A mentor lists, opens and downloads the packages of the course they launched from; an administrator
reaches any package; a learner never does (EXT-07). The session, the course links and the package
store are small fakes here, so these tests need no database; the SQL is in test_studio_packages_sql.py.
Test data only: made-up issuer, users and courses.
"""

from __future__ import annotations

import dataclasses
import datetime
import io
import json
import logging
import secrets
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient

from studio import messages
from studio.auth import SESSION_COOKIE, AccessRefused, Principal
from studio.config import Settings
from studio.course_access import CourseLink
from studio.db import PostgresPackages
from studio.logs import configure_logging
from studio.package_store import Author, Package, PackageStoreError, Version
from studio.web import create_app

ISS = "https://moodle.example.test"
LINK_A = "0b5f2c1e-0000-4000-8000-00000000000a"
LINK_B = "0b5f2c1e-0000-4000-8000-00000000000b"
PACKAGE_A = UUID("5a5a5a5a-0000-4000-8000-000000000001")
PACKAGE_B = UUID("5b5b5b5b-0000-4000-8000-000000000002")
EMPTY_PACKAGE = UUID("5c5c5c5c-0000-4000-8000-000000000003")
UNKNOWN = "00000000-0000-4000-8000-0000000000ff"
WHEN = datetime.datetime(2026, 12, 15, 9, 30, tzinfo=datetime.timezone.utc)
WHEN_TEXT = "2026-12-15T09:30:00Z"
ZIP_BYTES = b"PK\x03\x04 pretend this is the stored zip of package A"
HASH_A = "a" * 64
# Made up for each run: nothing secret is written in the repository.
AUTHOR_SUB = f"author-{secrets.token_hex(8)}"


def principal(role: str, context_id: str) -> Principal:
    return Principal(
        iss=ISS, sub="user-7", role=role, context_id=context_id, context_title=None
    )


PRINCIPALS = {
    "mentor-a": principal("mentor", "42"),
    "mentor-b": principal("mentor", "43"),
    "mentor-unlinked": principal("mentor", "99"),
    "admin": principal("administrator", "42"),
    "learner": principal("learner", "42"),
}


class FakeSessions:
    def session(self, cookie: str) -> Principal:
        if cookie not in PRINCIPALS:
            raise AccessRefused(401, "session_ended", messages.SESSION_ENDED)
        return PRINCIPALS[cookie]


class FakeLinks:
    """The two linked courses; context 99 has no row in `shared.course_link`."""

    def __init__(self) -> None:
        self.error: AccessRefused | None = None

    def find(self, iss: str, context_id: str) -> CourseLink | None:
        if self.error:
            raise self.error
        return {"42": CourseLink(id=LINK_A), "43": CourseLink(id=LINK_B)}.get(
            context_id
        )


def version(package_id: UUID, number: int = 3) -> Version:
    return Version(
        id=UUID("77777777-0000-4000-8000-000000000001"),
        package_id=package_id,
        number=number,
        content_hash=HASH_A,
        storage_path=f"packages/{package_id}/v{number}-aaaaaaaaaaaaaaaa.zip",
        author=Author(iss=ISS, sub=AUTHOR_SUB),
        created_at=WHEN,
    )


def package(package_id: UUID, link: str, slug: str, current: Version | None) -> Package:
    return Package(
        id=package_id,
        course_link_id=UUID(link),
        slug=slug,
        created_at=WHEN,
        current=current,
    )


class FakePackages:
    """What the routes ask the store: find, list a course, export a version."""

    def __init__(self) -> None:
        self.rows = {
            PACKAGE_A: package(
                PACKAGE_A, LINK_A, "build-ai-assistant", version(PACKAGE_A)
            ),
            PACKAGE_B: package(PACKAGE_B, LINK_B, "other-course", version(PACKAGE_B)),
            EMPTY_PACKAGE: package(EMPTY_PACKAGE, LINK_A, "no-version-yet", None),
        }
        self.error: PackageStoreError | None = None  # every call fails
        self.export_error: PackageStoreError | None = None  # only the export fails
        self.calls: list[tuple[str, object]] = []
        self.destinations: list[Path] = []

    def find(self, package_id: UUID) -> Package | None:
        self.calls.append(("find", package_id))
        if self.error:
            raise self.error
        return self.rows.get(package_id)

    def of_course(self, course_link_id: UUID) -> list[Package]:
        self.calls.append(("of_course", str(course_link_id)))
        if self.error:
            raise self.error
        return sorted(
            (p for p in self.rows.values() if p.course_link_id == course_link_id),
            key=lambda p: p.slug,
        )

    def export(self, found: Package, destination: Path) -> Version:
        self.calls.append(("export", found.id))
        self.destinations.append(destination)
        if self.export_error:
            destination.write_bytes(b"half a zip")  # a failure can leave a partial file
            raise self.export_error
        assert found.current is not None
        destination.write_bytes(ZIP_BYTES)
        return found.current


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


@pytest.fixture
def packages() -> FakePackages:
    return FakePackages()


@pytest.fixture
def links() -> FakeLinks:
    return FakeLinks()


@pytest.fixture
def app_client(
    packages: FakePackages, links: FakeLinks, log_stream: io.StringIO
) -> TestClient:
    app = create_app(
        Settings.from_env({}),
        sessions=FakeSessions(),
        course_links=links,
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False)


def as_user(client: TestClient, who: str) -> TestClient:
    client.cookies.set(SESSION_COOKIE, who)
    return client


def calls_named(packages: FakePackages, name: str) -> list[object]:
    return [value for call, value in packages.calls if call == name]


# --- who may use the routes (FR-S-10, SEC-02, EXT-07) -------------------------------------------

ROUTES = [
    "/api/packages",
    f"/api/packages/{PACKAGE_A}",
    f"/api/packages/{PACKAGE_A}/export",
]


@pytest.mark.parametrize("path", ROUTES)
def test_without_a_session_every_route_answers_401(
    app_client: TestClient, packages: FakePackages, path: str
) -> None:
    response = app_client.get(path)
    assert response.status_code == 401
    assert response.json()["error"] == "session_ended"
    assert packages.calls == []


@pytest.mark.parametrize("path", ROUTES)
def test_a_learner_is_refused_before_anything_is_read(
    app_client: TestClient, packages: FakePackages, path: str
) -> None:
    response = as_user(app_client, "learner").get(path)
    assert response.status_code == 403
    assert response.json()["error"] == "not_allowed"
    assert packages.calls == []


@pytest.mark.parametrize("path", ROUTES)
def test_without_a_package_store_the_routes_say_what_to_set(
    links: FakeLinks, log_stream: io.StringIO, path: str
) -> None:
    app = create_app(Settings.from_env({}), sessions=FakeSessions(), course_links=links)
    response = as_user(TestClient(app), "mentor-a").get(path)
    assert response.status_code == 503
    assert response.json()["error"] == "packages_not_configured"
    assert "STUDIO_DATABASE_URL" in response.json()["message"]
    assert "STUDIO_STORAGE_ROOT" in response.json()["message"]


# --- GET /api/packages ----------------------------------------------------------------------


def test_a_mentor_lists_only_the_packages_of_the_launch_course(
    app_client: TestClient, packages: FakePackages
) -> None:
    response = as_user(app_client, "mentor-a").get("/api/packages")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert [p["slug"] for p in body["packages"]] == [
        "build-ai-assistant",
        "no-version-yet",
    ]
    assert calls_named(packages, "of_course") == [LINK_A]


def test_the_list_shows_the_version_number_and_a_package_without_a_version(
    app_client: TestClient,
) -> None:
    body = as_user(app_client, "mentor-a").get("/api/packages").json()
    first, second = body["packages"]
    assert first == {
        "id": str(PACKAGE_A),
        "slug": "build-ai-assistant",
        "created_at": WHEN_TEXT,
        "current": {"number": 3, "content_hash": HASH_A, "created_at": WHEN_TEXT},
    }
    assert second["current"] is None


def test_dates_are_sent_in_utc_whatever_zone_the_database_answers_in(
    app_client: TestClient, packages: FakePackages
) -> None:
    zone = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    row = packages.rows[PACKAGE_A]
    assert row.current is not None
    packages.rows[PACKAGE_A] = dataclasses.replace(
        row,
        created_at=WHEN.astimezone(zone),
        current=dataclasses.replace(row.current, created_at=WHEN.astimezone(zone)),
    )
    answer = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}").json()
    assert answer["created_at"] == WHEN_TEXT
    assert answer["current"]["created_at"] == WHEN_TEXT


def test_the_answers_hold_no_author_no_storage_key_and_no_course_link(
    app_client: TestClient,
) -> None:
    mentor = as_user(app_client, "mentor-a")
    for path in ("/api/packages", f"/api/packages/{PACKAGE_A}"):
        text = mentor.get(path).text
        assert AUTHOR_SUB not in text
        assert ISS not in text
        assert "storage_path" not in text
        assert "packages/" not in text
        assert LINK_A not in text
        assert "course_link" not in text


def test_a_mentor_of_another_course_sees_that_courses_packages_not_these(
    app_client: TestClient, packages: FakePackages
) -> None:
    body = as_user(app_client, "mentor-b").get("/api/packages").json()
    assert [p["slug"] for p in body["packages"]] == ["other-course"]
    assert calls_named(packages, "of_course") == [LINK_B]


def test_a_mentor_whose_course_is_not_linked_is_told_so(
    app_client: TestClient, packages: FakePackages
) -> None:
    response = as_user(app_client, "mentor-unlinked").get("/api/packages")
    assert response.status_code == 403
    assert response.json()["error"] == "course_not_linked"
    assert calls_named(packages, "of_course") == []


def test_an_administrator_lists_the_launch_course_like_a_mentor(
    app_client: TestClient, packages: FakePackages
) -> None:
    response = as_user(app_client, "admin").get("/api/packages")
    assert response.status_code == 200
    assert calls_named(packages, "of_course") == [LINK_A]


def test_a_down_course_lookup_is_a_503_and_nothing_is_listed(
    app_client: TestClient, packages: FakePackages, links: FakeLinks
) -> None:
    links.error = AccessRefused(503, "database_unavailable", messages.DATABASE_DOWN)
    response = as_user(app_client, "mentor-a").get("/api/packages")
    assert response.status_code == 503
    assert packages.calls == []


# --- GET /api/packages/{id} -----------------------------------------------------------------


def test_a_mentor_opens_a_package_of_their_course(app_client: TestClient) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["slug"] == "build-ai-assistant"
    assert response.json()["current"]["number"] == 3


def test_a_package_without_a_version_opens_with_no_current_version(
    app_client: TestClient,
) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{EMPTY_PACKAGE}")
    assert response.status_code == 200
    assert response.json()["current"] is None


def test_a_package_of_another_course_is_a_403_with_nothing_of_it_shown(
    app_client: TestClient,
) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_B}")
    assert response.status_code == 403
    assert response.json() == {
        "error": "other_course",
        "message": messages.OTHER_COURSE,
    }


def test_an_administrator_opens_a_package_of_any_course(
    app_client: TestClient,
) -> None:
    response = as_user(app_client, "admin").get(f"/api/packages/{PACKAGE_B}")
    assert response.status_code == 200
    assert response.json()["slug"] == "other-course"


def test_an_unknown_package_is_a_404_with_a_plain_message(
    app_client: TestClient,
) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{UNKNOWN}")
    assert response.status_code == 404
    assert response.json() == {
        "error": "not_found",
        "message": messages.STORE_NOT_FOUND,
    }


@pytest.mark.parametrize(
    "bad",
    [
        "not-a-uuid",
        "1",
        "zzzzzzzz-zzzz-4zzz-8zzz-zzzzzzzzzzzz",  # the right length, not hexadecimal
        "x" * 300,
        "5a5a5a5a000040008000000000000001",  # no hyphens
        str(PACKAGE_A).upper(),  # one spelling only: lower case with hyphens
    ],
)
def test_an_id_that_is_not_in_canonical_form_is_a_404_and_never_reaches_the_store(
    app_client: TestClient, packages: FakePackages, bad: str
) -> None:
    for suffix in ("", "/export"):
        response = as_user(app_client, "mentor-a").get(f"/api/packages/{bad}{suffix}")
        assert response.status_code == 404
        assert response.json()["error"] == "not_found"
    assert packages.calls == []


# --- GET /api/packages/{id}/export ----------------------------------------------------------


def test_a_mentor_downloads_the_stored_zip_of_their_package(
    app_client: TestClient,
) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}/export")
    assert response.status_code == 200
    assert response.content == ZIP_BYTES
    assert response.headers["Content-Type"] == "application/zip"
    assert (
        response.headers["Content-Disposition"]
        == 'attachment; filename="build-ai-assistant-v3.zip"'
    )
    assert response.headers["Cache-Control"] == "no-store"


def test_the_temporary_copy_is_removed_once_the_zip_is_sent(
    app_client: TestClient, packages: FakePackages
) -> None:
    as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}/export")
    (destination,) = packages.destinations
    assert not destination.exists()
    assert not destination.parent.exists()


def test_the_temporary_copy_is_removed_when_the_export_fails(
    app_client: TestClient, packages: FakePackages
) -> None:
    packages.export_error = PackageStoreError(
        "storage_failed", messages.STORE_STORAGE_FAILED
    )
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}/export")
    assert response.status_code == 503
    (destination,) = packages.destinations
    assert not destination.exists()
    assert not destination.parent.exists()


def test_another_courses_package_is_not_exported(
    app_client: TestClient, packages: FakePackages
) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_B}/export")
    assert response.status_code == 403
    assert response.json()["error"] == "other_course"
    assert calls_named(packages, "export") == []


def test_an_administrator_exports_a_package_of_any_course(
    app_client: TestClient,
) -> None:
    response = as_user(app_client, "admin").get(f"/api/packages/{PACKAGE_B}/export")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"].endswith('other-course-v3.zip"')


def test_a_package_without_a_version_has_nothing_to_export(
    app_client: TestClient, packages: FakePackages
) -> None:
    response = as_user(app_client, "mentor-a").get(
        f"/api/packages/{EMPTY_PACKAGE}/export"
    )
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"
    assert calls_named(packages, "export") == []


def test_an_unknown_package_has_nothing_to_export(app_client: TestClient) -> None:
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{UNKNOWN}/export")
    assert response.status_code == 404


# --- store failures are read failures, not save failures (PRD UI-05) --------------------------

SAVE_WORDS = ("nothing was saved", "nothing was changed", "could not be stored")


def assert_fits_reading(message: str) -> None:
    for words in SAVE_WORDS:
        assert words not in message


@pytest.mark.parametrize("path", ROUTES)
def test_a_database_failure_is_a_503_with_a_message_that_fits_reading(
    app_client: TestClient, packages: FakePackages, path: str
) -> None:
    packages.error = PackageStoreError(
        "database_unavailable", messages.STORE_DATABASE_FAILED
    )
    response = as_user(app_client, "mentor-a").get(path)
    assert response.status_code == 503
    assert response.json() == {
        "error": "database_unavailable",
        "message": messages.PACKAGES_DATABASE_READ_FAILED,
    }
    assert_fits_reading(response.json()["message"])


def test_an_unreachable_storage_is_a_503_that_says_to_try_again(
    app_client: TestClient, packages: FakePackages
) -> None:
    packages.export_error = PackageStoreError(
        "storage_failed", messages.STORE_STORAGE_FAILED
    )
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}/export")
    assert response.status_code == 503
    assert response.json() == {
        "error": "storage_failed",
        "message": messages.PACKAGES_STORAGE_READ_FAILED,
    }
    assert_fits_reading(response.json()["message"])


def test_a_zip_that_no_longer_matches_its_hash_is_a_500_that_names_the_administrator(
    app_client: TestClient, packages: FakePackages
) -> None:
    packages.export_error = PackageStoreError(
        "storage_failed", messages.STORE_CONTENT_CHANGED
    )
    response = as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}/export")
    assert response.status_code == 500
    assert response.json() == {
        "error": "storage_failed",
        "message": messages.STORE_CONTENT_CHANGED,
    }


def test_a_store_error_the_routes_do_not_know_is_an_unnamed_500(
    app_client: TestClient, packages: FakePackages
) -> None:
    packages.error = PackageStoreError("something_new", "text with /secret/path in it")
    response = as_user(app_client, "mentor-a").get("/api/packages")
    assert response.status_code == 500
    assert "/secret/path" not in response.text


# --- the log never holds an id or a name -----------------------------------------------------


def test_the_access_log_names_the_route_template_not_the_package_id(
    app_client: TestClient, log_stream: io.StringIO
) -> None:
    as_user(app_client, "mentor-a").get(f"/api/packages/{PACKAGE_A}/export")
    text = log_stream.getvalue()
    assert "GET /api/packages/{package_id}/export" in text
    assert str(PACKAGE_A) not in text
    assert "build-ai-assistant" not in text
    lines = [json.loads(line) for line in text.splitlines() if line]
    assert any(line.get("status") == 200 for line in lines)


# --- PostgresPackages without a database --------------------------------------------------------


def test_an_unreachable_database_is_database_unavailable_and_its_text_is_not_kept() -> (
    None
):
    secret = secrets.token_hex(12)

    def connect() -> Any:
        raise psycopg.OperationalError(f"connection to {secret} failed")

    source = PostgresPackages(connect, None)  # type: ignore[arg-type]
    with pytest.raises(PackageStoreError) as caught:
        source.find(PACKAGE_A)
    assert caught.value.code == "database_unavailable"
    assert secret not in caught.value.message
    assert secret not in repr(caught.value)
    with pytest.raises(PackageStoreError) as listed:
        source.of_course(UUID(LINK_A))
    assert listed.value.code == "database_unavailable"


def test_a_slow_database_that_times_out_is_database_unavailable() -> None:
    def connect() -> Any:
        raise TimeoutError("timed out")

    source = PostgresPackages(connect, None)  # type: ignore[arg-type]
    with pytest.raises(PackageStoreError) as caught:
        source.find(PACKAGE_A)
    assert caught.value.code == "database_unavailable"


# --- the service builds the package source from its settings -----------------------------------


def test_the_service_reads_packages_only_with_a_database_and_a_storage_folder(
    tmp_path: Path, log_stream: io.StringIO
) -> None:
    url = f"postgresql://studio:{secrets.token_hex(8)}@db.example.test:5432/learnops"
    root = str(tmp_path / "store")
    both = create_app(
        Settings.from_env({"STUDIO_DATABASE_URL": url, "STUDIO_STORAGE_ROOT": root}),
        sessions=FakeSessions(),
    )
    assert isinstance(both.state.packages, PostgresPackages)
    only_db = create_app(
        Settings.from_env({"STUDIO_DATABASE_URL": url}), sessions=FakeSessions()
    )
    assert only_db.state.packages is None
    only_storage = create_app(
        Settings.from_env({"STUDIO_STORAGE_ROOT": root}), sessions=FakeSessions()
    )
    assert only_storage.state.packages is None
    neither = create_app(Settings.from_env({}), sessions=FakeSessions())
    assert neither.state.packages is None

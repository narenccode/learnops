"""FR-S-03, FR-S-10: `GET /api/packages/{id}/validation` shows what the worker recorded."""

from __future__ import annotations

import io
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient
from test_studio_packages_web import (  # noqa: F401  (fixtures, used by name)
    EMPTY_PACKAGE,
    PACKAGE_A,
    PACKAGE_B,
    FakeLinks,
    FakePackages,
    FakeSessions,
    as_user,
    links,
    log_stream,
)

from studio.config import Settings
from studio.package_store import PackageStoreError
from studio.validations import read_validation
from studio.web import create_app

RESULT = {"ok": False, "errors": [{"message": "A file is missing."}], "findings": []}


class ValidatedPackages(FakePackages):
    def __init__(self) -> None:
        super().__init__()
        self.validation: tuple[str, dict[str, Any] | None] = ("done", RESULT)

    def validation_of(self, version_id: UUID) -> tuple[str, dict[str, Any] | None]:
        self.calls.append(("validation_of", version_id))
        return self.validation


@pytest.fixture
def packages() -> ValidatedPackages:
    return ValidatedPackages()


@pytest.fixture
def client(
    packages: ValidatedPackages,
    links: FakeLinks,  # noqa: F811
    log_stream: io.StringIO,  # noqa: F811
) -> TestClient:
    app = create_app(
        Settings.from_env({}),
        sessions=FakeSessions(),
        course_links=links,
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False)


def get(client: TestClient, package_id: UUID, who: str = "mentor-a") -> Any:
    return as_user(client, who).get(f"/api/packages/{package_id}/validation")


def test_a_mentor_reads_the_result_of_the_current_version(
    client: TestClient, packages: ValidatedPackages
) -> None:
    response = get(client, PACKAGE_A)
    assert response.status_code == 200
    assert response.json() == {"version": 3, "state": "done", "result": RESULT}
    current = packages.rows[PACKAGE_A].current
    assert current is not None
    assert ("validation_of", current.id) in packages.calls


def test_a_version_still_waiting_has_no_result(
    client: TestClient, packages: ValidatedPackages
) -> None:
    packages.validation = ("queued", None)
    assert get(client, PACKAGE_A).json() == {
        "version": 3,
        "state": "queued",
        "result": None,
    }


@pytest.mark.parametrize(
    ("package_id", "who", "status"),
    [
        (PACKAGE_B, "mentor-a", 403),  # another course
        (PACKAGE_A, "learner", 403),
        (EMPTY_PACKAGE, "mentor-a", 404),
    ],
)
def test_nothing_is_read_for_someone_or_something_without_a_result(
    client: TestClient,
    packages: ValidatedPackages,
    package_id: UUID,
    who: str,
    status: int,
) -> None:
    assert get(client, package_id, who).status_code == status
    assert not [call for call, _ in packages.calls if call == "validation_of"]


def test_without_a_session_it_is_a_401(client: TestClient) -> None:
    assert client.get(f"/api/packages/{PACKAGE_A}/validation").status_code == 401


def test_a_database_that_is_down_is_a_503(
    client: TestClient, packages: ValidatedPackages
) -> None:
    packages.error = PackageStoreError("database_unavailable", "down")
    assert get(client, PACKAGE_A).status_code == 503


class _QueryFails:
    """A connection that opened and then failed on the query: the error holds the database address."""

    def execute(self, *_: object) -> None:
        raise psycopg.OperationalError(
            "lost connection to postgresql://someone:secret@db/x"
        )


def test_a_failed_validation_query_is_database_unavailable() -> None:
    with pytest.raises(PackageStoreError) as caught:
        read_validation(_QueryFails(), UUID(int=1))  # type: ignore[arg-type]
    assert caught.value.code == "database_unavailable"
    assert "secret" not in str(caught.value.message)
    assert caught.value.__suppress_context__

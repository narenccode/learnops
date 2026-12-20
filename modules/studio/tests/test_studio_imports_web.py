"""FR-S-08, FR-S-10, SEC-02, SEC-05, SEC-09: a package made from an uploaded Moodle backup (design
section 6, `POST /api/imports`).

The session, the course links and the package store are the fakes of the other route tests, and the
backup is the B8.2 sample built by Studio. Test data only.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import yaml
from fastapi.testclient import TestClient
from test_reverse_import import base_files, write
from test_studio_packages_create import (
    HEADERS,
    LINK_A,
    NEW_PACKAGE,
    WritingPackages,
    as_user,
    make_client,
)
from test_studio_packages_web import FakeLinks, log_stream  # noqa: F401

from studio import messages
from studio.package_store import Package, PackageStoreError


class CapturingPackages(WritingPackages):
    """Keeps the text of course.yaml: the folder is removed when the request ends."""

    def __init__(self) -> None:
        super().__init__()
        self.course: dict[str, Any] = {}

    def create(
        self, course_link_id: UUID, slug: str, folder: Path, *args: Any, **kwargs: Any
    ) -> Package:
        self.course = yaml.safe_load((folder / "course.yaml").read_text("utf-8"))
        return super().create(course_link_id, slug, folder, *args, **kwargs)


@pytest.fixture
def packages() -> CapturingPackages:
    return CapturingPackages()


@pytest.fixture
def client(
    packages: CapturingPackages,
    log_stream: io.StringIO,  # noqa: F811
) -> Iterator[TestClient]:
    yield make_client(packages, FakeLinks())


@pytest.fixture
def backup(tmp_path: Path) -> bytes:
    return write(base_files(), tmp_path).read_bytes()


def send(
    client: TestClient,
    body: bytes,
    who: str = "mentor-a",
    *,
    query: str = "",
    headers: dict[str, str] | None = None,
) -> Any:
    as_user(client, who)
    return client.post(
        f"/api/imports{query}",
        content=body,
        headers=HEADERS if headers is None else headers,
    )


def test_a_backup_becomes_a_package_of_the_launch_course_with_its_report(
    client: TestClient, packages: CapturingPackages, backup: bytes
) -> None:
    response = send(client, backup)
    assert response.status_code == 201
    answer = response.json()
    assert answer["package"]["id"] == str(NEW_PACKAGE)
    assert answer["ok"] is True
    assert answer["sections"] > 0 and answer["activities"] > 0
    assert all(set(item) == {"kind", "place", "message"} for item in answer["report"])
    assert response.headers["cache-control"] == "no-store"
    (call,) = packages.created
    assert call["course_link_id"] == UUID(LINK_A)
    assert "course.yaml" in call["files"] and len(call["files"]) > 1
    # Without ?slug the package takes the slug the import made.
    assert call["slug"] == packages.course["course"]["slug"]


def test_a_slug_in_the_address_names_the_package_and_its_course_yaml(
    client: TestClient, packages: CapturingPackages, backup: bytes
) -> None:
    assert send(client, backup, query="?slug=my-course").status_code == 201
    assert packages.created[0]["slug"] == "my-course"
    assert packages.course["course"]["slug"] == "my-course"


def test_a_bad_slug_is_refused_before_the_body_is_read(
    client: TestClient, packages: CapturingPackages, backup: bytes
) -> None:
    response = send(client, backup, query="?slug=Not%20A%20Slug")
    assert (response.status_code, response.json()["error"]) == (400, "bad_slug")
    assert packages.created == []


@pytest.mark.parametrize(
    ("who", "headers", "status"),
    [
        ("learner", None, 403),
        ("mentor-a", {"Origin": HEADERS["Origin"]}, 403),  # no CSRF token
        ("mentor-a", {**HEADERS, "Origin": "https://elsewhere.invalid"}, 403),
    ],
)
def test_who_may_not_import(
    client: TestClient,
    packages: CapturingPackages,
    backup: bytes,
    who: str,
    headers: dict[str, str] | None,
    status: int,
) -> None:
    assert send(client, backup, who, headers=headers).status_code == status
    assert packages.created == []


def test_without_a_session_nothing_is_imported(
    client: TestClient, packages: CapturingPackages, backup: bytes
) -> None:
    response = client.post("/api/imports", content=backup, headers=HEADERS)
    assert response.status_code == 401
    assert packages.created == []


def test_a_file_that_is_not_a_backup_is_refused_with_a_sentence(
    client: TestClient, packages: CapturingPackages
) -> None:
    response = send(client, b"not a backup")
    assert (response.status_code, response.json()["error"]) == (400, "bad_backup")
    assert response.json()["message"]
    assert packages.created == []


def test_an_upload_over_the_limit_is_refused(
    packages: CapturingPackages, backup: bytes
) -> None:
    small = make_client(
        packages,
        FakeLinks(),
        {"GATEWAY_BASE_URL": HEADERS["Origin"], "STUDIO_MAX_UPLOAD_MB": "1"},
    )
    response = send(small, b"x" * (1024 * 1024 + 1))
    assert response.status_code == 413
    assert packages.created == []


def test_a_taken_slug_is_a_409(
    client: TestClient, packages: CapturingPackages, backup: bytes
) -> None:
    packages.create_error = PackageStoreError("slug_taken", messages.STORE_SLUG_TAKEN)
    response = send(client, backup)
    assert (response.status_code, response.json()["error"]) == (409, "slug_taken")


def test_the_log_holds_no_text_of_the_backup(
    client: TestClient,
    backup: bytes,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    send(client, backup)
    assert "wk-01" not in log_stream.getvalue()

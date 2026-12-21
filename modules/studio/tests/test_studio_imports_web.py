"""FR-S-08, FR-S-10, OPS-10, SEC-02, SEC-05, SEC-09: an uploaded Moodle backup is queued for the worker
(`POST /api/imports`) and its job is read (`GET /api/imports/{id}`).

The session and the course links are the fakes of the other route tests, and so is the import queue: what
the worker makes of a backup is tested in test_studio_import_queue_sql.py. Test data only.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from test_studio_packages_create import (
    HEADERS,
    LINK_A,
    WritingPackages,
    as_user,
    make_client,
)
from test_studio_packages_web import FakeLinks, log_stream  # noqa: F401

from studio import messages
from studio.import_queue import ImportJob
from studio.package_store import PackageStoreError


JOB = UUID("0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11")
MADE = UUID("7c1f2a5e-8d0b-4c1e-9f57-0d3b1a2c4e66")


def job(state: str = "queued", **change: Any) -> ImportJob:
    values: dict[str, Any] = {
        "id": JOB,
        "course_link_id": UUID(LINK_A),
        "state": state,
        "messages": (),
        "package_id": None,
        "slug": None,
        "summary": None,
        **change,
    }
    return ImportJob(**values)


class QueueingPackages(WritingPackages):
    """Keeps what was queued, and answers reads with the job the test set."""

    def __init__(self) -> None:
        super().__init__()
        self.queued: list[dict[str, Any]] = []
        self.jobs: dict[UUID, ImportJob] = {}
        self.queue_error: PackageStoreError | None = None

    def request_import(
        self,
        course_link_id: UUID,
        slug: str,
        archive: Path,
        author: Any,
        *,
        context_id: str,
    ) -> UUID:
        if self.queue_error:
            raise self.queue_error
        self.queued.append(
            {
                "course_link_id": course_link_id,
                "slug": slug,
                "body": archive.read_bytes(),
                "sub": author.sub,
            }
        )
        return JOB

    def find_import(self, import_id: UUID) -> ImportJob | None:
        return self.jobs.get(import_id)


@pytest.fixture
def packages() -> QueueingPackages:
    return QueueingPackages()


@pytest.fixture
def client(
    packages: QueueingPackages,
    log_stream: io.StringIO,  # noqa: F811
) -> Iterator[TestClient]:
    yield make_client(packages, FakeLinks())


BACKUP = b"the bytes of a backup"


def send(
    client: TestClient,
    body: bytes = BACKUP,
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


def read(client: TestClient, job_id: str = str(JOB), who: str = "mentor-a") -> Any:
    as_user(client, who)
    return client.get(f"/api/imports/{job_id}")


def test_a_backup_is_queued_for_the_launch_course(
    client: TestClient, packages: QueueingPackages
) -> None:
    response = send(client)
    assert response.status_code == 202
    assert response.json() == {"id": str(JOB), "state": "queued"}
    assert response.headers["cache-control"] == "no-store"
    (call,) = packages.queued
    assert call["course_link_id"] == UUID(LINK_A)
    assert (call["slug"], call["body"]) == ("", BACKUP)
    assert packages.created == []  # the request makes no package itself


def test_a_slug_in_the_address_is_queued_with_the_backup(
    client: TestClient, packages: QueueingPackages
) -> None:
    assert send(client, query="?slug=my-course").status_code == 202
    assert packages.queued[0]["slug"] == "my-course"


def test_a_bad_slug_is_refused_before_the_body_is_read(
    client: TestClient, packages: QueueingPackages
) -> None:
    response = send(client, query="?slug=Not%20A%20Slug")
    assert (response.status_code, response.json()["error"]) == (400, "bad_slug")
    assert packages.queued == []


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
    packages: QueueingPackages,
    who: str,
    headers: dict[str, str] | None,
    status: int,
) -> None:
    assert send(client, who=who, headers=headers).status_code == status
    assert packages.queued == []


def test_without_a_session_nothing_is_queued_or_read(
    client: TestClient, packages: QueueingPackages
) -> None:
    assert (
        client.post("/api/imports", content=BACKUP, headers=HEADERS).status_code == 401
    )
    assert client.get(f"/api/imports/{JOB}").status_code == 401
    assert packages.queued == []


def test_an_upload_over_the_limit_is_refused(packages: QueueingPackages) -> None:
    small = make_client(
        packages,
        FakeLinks(),
        {"GATEWAY_BASE_URL": HEADERS["Origin"], "STUDIO_MAX_UPLOAD_MB": "1"},
    )
    response = send(small, b"x" * (1024 * 1024 + 1))
    assert response.status_code == 413
    assert packages.queued == []


def test_a_queue_that_cannot_be_written_is_a_503(
    client: TestClient, packages: QueueingPackages
) -> None:
    packages.queue_error = PackageStoreError(
        "database_unavailable", messages.STORE_DATABASE_FAILED
    )
    response = send(client)
    assert (response.status_code, response.json()["error"]) == (
        503,
        "database_unavailable",
    )


def test_a_waiting_import_is_read(
    client: TestClient, packages: QueueingPackages
) -> None:
    packages.jobs[JOB] = job("running")
    response = read(client)
    assert response.status_code == 200
    assert response.json() == {
        "id": str(JOB),
        "state": "running",
        "messages": [],
        "result": None,
    }
    assert response.headers["cache-control"] == "no-store"


def test_a_finished_import_shows_its_package_and_report(
    client: TestClient, packages: QueueingPackages
) -> None:
    item = {"kind": "warning", "place": "week 1", "message": "Check this."}
    packages.jobs[JOB] = job(
        "done",
        package_id=MADE,
        slug="intro",
        summary={"ok": True, "sections": 4, "activities": 9, "report": [item]},
    )
    assert read(client).json()["result"] == {
        "package": {"id": str(MADE), "slug": "intro"},
        "ok": True,
        "sections": 4,
        "activities": 9,
        "report": [item],
    }


def test_a_failed_import_says_why(
    client: TestClient, packages: QueueingPackages
) -> None:
    packages.jobs[JOB] = job("failed", messages=("Choose another name.",))
    answer = read(client).json()
    assert (answer["state"], answer["messages"], answer["result"]) == (
        "failed",
        ["Choose another name."],
        None,
    )


@pytest.mark.parametrize("job_id", [str(uuid4()), "not-an-id"])
def test_an_import_that_is_not_there_is_404(client: TestClient, job_id: str) -> None:
    assert read(client, job_id).status_code == 404


def test_an_import_of_another_course_is_refused(
    client: TestClient, packages: QueueingPackages
) -> None:
    packages.jobs[JOB] = job(course_link_id=uuid4())
    assert read(client).status_code == 403
    assert read(client, who="learner").status_code == 403


def test_the_log_holds_no_text_of_the_backup(
    client: TestClient,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    send(client)
    assert BACKUP.decode() not in log_stream.getvalue()

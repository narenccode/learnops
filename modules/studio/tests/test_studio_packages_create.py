"""FR-S-02, FR-S-10, SEC-02, SEC-05, SEC-09: creating a package from an uploaded zip (design section 6).

`POST /api/packages?slug=<slug>` takes the zip as the raw body. A mentor of the course (or an
administrator) may use it; a learner never may (EXT-07). The order of the checks is part of the
behaviour: session, role, CSRF token and Origin, slug, course, then the size announced by
`Content-Length`, and only then is the body read. The save does not run the B1 check (design item 36:
validation is queued for the worker), so a package with B1 errors is stored too.

The session, the course links and the package store are small fakes here, so these tests need no
database; the SQL is in test_studio_packages_sql.py. Test data only: made-up issuer, users and courses.
"""

from __future__ import annotations

import asyncio
import dataclasses
import io
import secrets
import zipfile
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from test_studio_packages_web import (
    ISS,
    LINK_A,
    LINK_B,
    PRINCIPALS,
    WHEN,
    FakeLinks,
    FakePackages,
    FakeSessions,
    log_stream,  # noqa: F401  (a fixture, used by name)
    version,
)

from studio import messages
from studio.auth import SESSION_COOKIE, AccessRefused, Principal
from studio.config import Settings
from studio.package_store import Author, Package, PackageStoreError
from studio.package_zip import Limits
from studio.packages_web import _receive
from studio.web import create_app

BASE_URL = "https://gateway.example.test"
# Made up for each run: nothing secret is written in the repository.
CSRF = secrets.token_hex(16)
HEADERS = {"X-LearnOps-CSRF": CSRF, "Origin": BASE_URL}
NEW_PACKAGE = UUID("5d5d5d5d-0000-4000-8000-000000000004")
COURSE_YAML = b"title: A made-up course\n"
SETTINGS_ENV = {"GATEWAY_BASE_URL": BASE_URL}


def with_token(who: str) -> Principal:
    return dataclasses.replace(PRINCIPALS[who], csrf_token=CSRF)


class SessionsWithToken(FakeSessions):
    def session(self, cookie: str) -> Principal:
        found = super().session(cookie)
        return dataclasses.replace(found, csrf_token=CSRF)


class WritingPackages(FakePackages):
    """The read fake of the other test file, with a save."""

    def __init__(self) -> None:
        super().__init__()
        self.created: list[dict[str, object]] = []
        self.create_error: PackageStoreError | None = None

    def create(
        self,
        course_link_id: UUID,
        slug: str,
        folder: Path,
        author: Author,
        *,
        context_id: str,
        limits: Limits | None = None,
    ) -> Package:
        files = sorted(
            path.relative_to(folder).as_posix()
            for path in folder.rglob("*")
            if path.is_file()
        )
        self.created.append(
            {
                "course_link_id": course_link_id,
                "slug": slug,
                "files": files,
                "folder": folder,
                "author": author,
                "context_id": context_id,
                "limits": limits,
            }
        )
        if self.create_error:
            raise self.create_error
        return Package(
            id=NEW_PACKAGE,
            course_link_id=course_link_id,
            slug=slug,
            created_at=WHEN,
            current=version(NEW_PACKAGE, number=1),
        )


def zip_of(entries: dict[str, bytes] | None = None) -> bytes:
    entries = {"course.yaml": COURSE_YAML} if entries is None else entries
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as handle:
        for name, data in entries.items():
            handle.writestr(name, data)
    return buffer.getvalue()


@pytest.fixture
def packages() -> WritingPackages:
    return WritingPackages()


@pytest.fixture
def links() -> FakeLinks:
    return FakeLinks()


def make_client(
    packages: WritingPackages | None,
    links: FakeLinks,
    env: dict[str, str] | None = None,
) -> TestClient:
    app = create_app(
        Settings.from_env(SETTINGS_ENV if env is None else env),
        sessions=SessionsWithToken(),
        course_links=links,
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> Iterator[TestClient]:
    yield make_client(packages, links)


def as_user(client: TestClient, who: str) -> TestClient:
    client.cookies.set(SESSION_COOKIE, who)
    return client


def upload(
    client: TestClient,
    who: str = "mentor-a",
    *,
    slug: str | None = "new-course",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    as_user(client, who)
    url = "/api/packages" if slug is None else f"/api/packages?slug={slug}"
    return client.post(
        url,
        content=zip_of() if body is None else body,
        headers=HEADERS if headers is None else headers,
    )


# --- who may create (FR-S-10, SEC-02, EXT-07) ---------------------------------------------------


def test_without_a_session_nothing_is_created(
    client: TestClient, packages: WritingPackages
) -> None:
    response = client.post("/api/packages?slug=x", content=zip_of(), headers=HEADERS)
    assert response.status_code == 401
    assert response.json()["error"] == "session_ended"
    assert packages.created == []


def test_a_learner_is_refused_and_nothing_is_created(
    client: TestClient, packages: WritingPackages
) -> None:
    response = upload(client, "learner")
    assert response.status_code == 403  # type: ignore[attr-defined]
    assert response.json()["error"] == "not_allowed"  # type: ignore[attr-defined]
    assert packages.created == []


@pytest.mark.parametrize("who", ["mentor-a", "admin"])
def test_a_mentor_and_an_administrator_create_a_package_of_the_launch_course(
    client: TestClient, packages: WritingPackages, who: str
) -> None:
    response = upload(client, who, slug="build-ai")
    assert response.status_code == 201  # type: ignore[attr-defined]
    body = response.json()  # type: ignore[attr-defined]
    assert body["id"] == str(NEW_PACKAGE)
    assert body["slug"] == "build-ai"
    assert body["current"]["number"] == 1
    assert response.headers["cache-control"] == "no-store"  # type: ignore[attr-defined]
    (call,) = packages.created
    assert call["course_link_id"] == UUID(
        LINK_A
    )  # the course of the launch, never of the body
    assert call["slug"] == "build-ai"
    assert call["files"] == ["course.yaml"]
    assert call["context_id"] == PRINCIPALS[who].context_id
    assert call["author"] == Author(iss=ISS, sub=PRINCIPALS[who].sub)


def test_the_answer_holds_no_author_no_storage_path_and_no_course_link(
    client: TestClient,
) -> None:
    response = upload(client)
    text = response.text  # type: ignore[attr-defined]
    assert "author" not in text and "storage" not in text and LINK_A not in text


def test_the_unpacked_folder_is_gone_afterwards(
    client: TestClient, packages: WritingPackages
) -> None:
    upload(client)
    folder = packages.created[0]["folder"]
    assert isinstance(folder, Path) and not folder.exists()


def test_the_unpacked_folder_is_gone_when_the_save_fails(
    client: TestClient, packages: WritingPackages
) -> None:
    packages.create_error = PackageStoreError("slug_taken", messages.STORE_SLUG_TAKEN)
    upload(client)
    folder = packages.created[0]["folder"]
    assert isinstance(folder, Path) and not folder.exists()


# --- the CSRF token and the Origin (SEC-09) ------------------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": BASE_URL},  # no token
        {"X-LearnOps-CSRF": CSRF},  # no Origin
        {"X-LearnOps-CSRF": "x" * len(CSRF), "Origin": BASE_URL},  # wrong token
        {"X-LearnOps-CSRF": CSRF, "Origin": "https://evil.example.test"},  # other site
        {"X-LearnOps-CSRF": CSRF, "Origin": "null"},
        {},
    ],
)
def test_a_save_without_the_right_token_and_origin_is_refused(
    client: TestClient, packages: WritingPackages, headers: dict[str, str]
) -> None:
    response = upload(client, headers=headers)
    assert response.status_code == 403  # type: ignore[attr-defined]
    assert response.json()["error"] == "csrf_refused"  # type: ignore[attr-defined]
    assert packages.created == []


def test_the_csrf_check_comes_before_the_size_and_the_slug(
    client: TestClient, packages: WritingPackages
) -> None:
    response = upload(client, slug="Bad Slug", headers={})
    assert response.json()["error"] == "csrf_refused"  # type: ignore[attr-defined]


def test_a_session_that_has_no_token_never_passes(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    app = create_app(
        Settings.from_env(SETTINGS_ENV),
        sessions=FakeSessions(),  # its principals carry no token
        course_links=links,
        packages=packages,
    )
    response = upload(TestClient(app, raise_server_exceptions=False))
    assert response.status_code == 403  # type: ignore[attr-defined]
    assert response.json()["error"] == "csrf_refused"  # type: ignore[attr-defined]


def test_without_the_gateway_address_the_save_is_a_503_that_names_the_variable(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    response = upload(make_client(packages, links, env={}))
    assert response.status_code == 503  # type: ignore[attr-defined]
    assert response.json()["error"] == "gateway_url_not_set"  # type: ignore[attr-defined]
    assert "GATEWAY_BASE_URL" in response.json()["message"]  # type: ignore[attr-defined]
    assert packages.created == []


# --- the slug and the course ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "slug", [None, "", "Bad Slug", "UPPER", "-lead", "trail-", "a--b", "a/b"]
)
def test_a_slug_that_is_not_the_b1_form_is_a_400_and_nothing_is_created(
    client: TestClient, packages: WritingPackages, slug: str | None
) -> None:
    response = upload(client, slug=slug)
    assert response.status_code == 400  # type: ignore[attr-defined]
    assert response.json()["error"] == "bad_slug"  # type: ignore[attr-defined]
    assert packages.created == []


def test_a_long_slug_of_the_b1_form_is_not_refused_by_the_route(
    client: TestClient, packages: WritingPackages
) -> None:
    """B1 gives the slug a pattern and no length, so the route adds no limit of its own (review of #432)."""
    slug = "a" * 400
    response = upload(client, slug=slug)
    assert response.status_code == 201  # type: ignore[attr-defined]
    assert packages.created[0]["slug"] == slug


def test_a_course_that_is_not_linked_gets_a_403(
    client: TestClient, packages: WritingPackages
) -> None:
    response = upload(client, "mentor-unlinked")
    assert response.status_code == 403  # type: ignore[attr-defined]
    assert response.json()["error"] == "course_not_linked"  # type: ignore[attr-defined]
    assert packages.created == []


def test_another_course_is_reached_only_through_its_own_launch(
    client: TestClient, packages: WritingPackages
) -> None:
    upload(client, "mentor-b")
    assert packages.created[0]["course_link_id"] == UUID(LINK_B)


# --- the size (SEC-05) ---------------------------------------------------------------------------


def test_a_body_without_a_length_is_a_411_and_is_not_read(
    client: TestClient, packages: WritingPackages
) -> None:
    def chunks() -> Iterator[bytes]:
        yield zip_of()

    as_user(client, "mentor-a")
    response = client.post("/api/packages?slug=x", content=chunks(), headers=HEADERS)
    assert response.status_code == 411
    assert response.json()["error"] == "length_required"
    assert packages.created == []


def test_a_body_longer_than_the_limit_is_a_413_that_names_the_limit(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    env = {**SETTINGS_ENV, "STUDIO_MAX_UPLOAD_MB": "1"}
    response = upload(make_client(packages, links, env), body=b"x" * (1024 * 1024 + 1))
    assert response.status_code == 413  # type: ignore[attr-defined]
    assert response.json()["error"] == "upload_too_large"  # type: ignore[attr-defined]
    assert "1 MB" in response.json()["message"]  # type: ignore[attr-defined]
    assert packages.created == []


def test_a_body_that_is_longer_than_it_announced_is_cut_off(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    """A lying Content-Length must not let a larger body through."""
    env = {**SETTINGS_ENV, "STUDIO_MAX_UPLOAD_MB": "1"}
    client = make_client(packages, links, env)
    headers = {**HEADERS, "Content-Length": "100"}
    response = upload(client, body=b"x" * (2 * 1024 * 1024), headers=headers)
    assert response.status_code in (400, 413)  # type: ignore[attr-defined]
    assert packages.created == []


def test_the_body_is_cut_off_at_the_limit_while_it_is_read(tmp_path: Path) -> None:
    """A header that lies must not make Studio write more than the limit to disk or read on and on."""
    consumed: list[int] = []

    class Body:
        async def stream(self) -> Iterator[bytes]:  # type: ignore[override]
            for number in range(50):
                consumed.append(number)
                yield b"x" * 1024

    target = tmp_path / "upload.zip"
    with pytest.raises(AccessRefused) as caught:
        asyncio.run(_receive(Body(), target, Limits(max_upload_bytes=4096)))  # type: ignore[arg-type]
    assert caught.value.status == 413
    assert len(consumed) <= 6  # it stopped just past the limit, not after all 50 chunks
    assert target.stat().st_size <= 4096


def test_a_zip_that_unpacks_to_too_much_is_refused_with_the_limit(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    env = {**SETTINGS_ENV, "STUDIO_MAX_UNZIPPED_MB": "1"}
    body = zip_of({"course.yaml": COURSE_YAML, "big.bin": b"\0" * (3 * 1024 * 1024)})
    response = upload(make_client(packages, links, env), body=body)
    assert response.status_code == 413  # type: ignore[attr-defined]
    assert response.json()["error"] == "unzipped_too_large"  # type: ignore[attr-defined]
    assert packages.created == []


def test_a_zip_with_too_many_entries_is_refused(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    env = {**SETTINGS_ENV, "STUDIO_MAX_ZIP_ENTRIES": "3"}
    body = zip_of({"course.yaml": COURSE_YAML, **{f"f{i}.txt": b"x" for i in range(5)}})
    response = upload(make_client(packages, links, env), body=body)
    assert response.status_code == 413  # type: ignore[attr-defined]
    assert response.json()["error"] == "too_many_entries"  # type: ignore[attr-defined]


# --- the zip itself ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (b"this is not a zip", "not_a_zip"),
        (zip_of({"notes.txt": b"no course.yaml"}), "no_course_yaml"),
        (zip_of({"course.yaml": COURSE_YAML, "../escape.txt": b"x"}), "unsafe_entry"),
        (zip_of({"course.yaml": COURSE_YAML, "/abs.txt": b"x"}), "unsafe_entry"),
    ],
)
def test_a_zip_that_cannot_be_used_is_a_400_with_its_own_code(
    client: TestClient, packages: WritingPackages, body: bytes, code: str
) -> None:
    response = upload(client, body=body)
    assert response.status_code == 400  # type: ignore[attr-defined]
    assert response.json()["error"] == code  # type: ignore[attr-defined]
    assert response.json()["message"]  # type: ignore[attr-defined]
    assert packages.created == []


def test_a_package_with_b1_errors_is_stored_because_the_save_does_not_validate(
    client: TestClient, packages: WritingPackages
) -> None:
    """Design item 36: validation is queued for the worker; a mentor can save work in progress."""
    body = zip_of({"course.yaml": b"this: is\nnot: a valid course\n"})
    response = upload(client, body=body)
    assert response.status_code == 201  # type: ignore[attr-defined]
    assert len(packages.created) == 1


def test_the_save_never_calls_the_b1_check(
    client: TestClient, packages: WritingPackages, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Design item 36: the worker validates. A save that validated would be slow and would refuse work in progress."""

    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("the save must not run the B1 check")

    monkeypatch.setattr("studio.package_zip.validate_package", boom)
    assert upload(client).status_code == 201  # type: ignore[attr-defined]
    assert len(packages.created) == 1


def test_a_body_of_exactly_the_limit_is_read_and_one_byte_more_is_not(
    packages: WritingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    env = {**SETTINGS_ENV, "STUDIO_MAX_UPLOAD_MB": "1"}
    client = make_client(packages, links, env)
    exact = upload(client, body=b"x" * (1024 * 1024))
    assert exact.status_code == 400  # type: ignore[attr-defined]  # read, and not a zip
    assert exact.json()["error"] == "not_a_zip"  # type: ignore[attr-defined]
    more = upload(client, body=b"x" * (1024 * 1024 + 1))
    assert more.status_code == 413  # type: ignore[attr-defined]


# --- what the store says -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "message", "status"),
    [
        ("slug_taken", messages.STORE_SLUG_TAKEN, 409),
        ("bad_slug", messages.STORE_SLUG_BAD, 400),
        ("not_found", messages.STORE_NOT_FOUND, 404),
        ("database_unavailable", messages.STORE_DATABASE_FAILED, 503),
        ("storage_failed", messages.STORE_STORAGE_FAILED, 503),
        ("audit_failed", messages.STORE_AUDIT_FAILED, 503),
        ("read_failed", messages.STORE_READBACK_FAILED, 500),
        ("something_new", "text of a future code", 500),
    ],
)
def test_a_store_error_is_answered_with_its_status_and_the_store_text(
    client: TestClient,
    packages: WritingPackages,
    code: str,
    message: str,
    status: int,
) -> None:
    packages.create_error = PackageStoreError(code, message)
    response = upload(client)
    assert response.status_code == status  # type: ignore[attr-defined]
    assert response.json()["error"] == code or status == 500  # type: ignore[attr-defined]
    assert response.json()["message"]  # type: ignore[attr-defined]
    assert response.headers["cache-control"] == "no-store"  # type: ignore[attr-defined]


def test_an_unknown_store_code_does_not_leak_its_text(
    client: TestClient, packages: WritingPackages
) -> None:
    packages.create_error = PackageStoreError(
        "something_new", "secret host db.internal:5432"
    )
    response = upload(client)
    assert "db.internal" not in response.text  # type: ignore[attr-defined]


def test_without_a_store_the_save_is_a_503(
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    response = upload(make_client(None, links))
    assert response.status_code == 503  # type: ignore[attr-defined]
    assert response.json()["error"] == "packages_not_configured"  # type: ignore[attr-defined]


# --- logs and methods ----------------------------------------------------------------------------


def test_the_log_holds_the_route_but_no_token_slug_origin_or_zip(
    client: TestClient,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    upload(client, slug="private-course-name")
    text = log_stream.getvalue()
    assert "POST /api/packages" in text
    for secret in (CSRF, "private-course-name", BASE_URL, "course.yaml"):
        assert secret not in text


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_the_collection_takes_no_other_writes(
    client: TestClient, packages: WritingPackages, method: str
) -> None:
    as_user(client, "mentor-a")
    response = getattr(client, method)("/api/packages", headers=HEADERS)
    assert response.status_code == 405
    assert packages.created == []

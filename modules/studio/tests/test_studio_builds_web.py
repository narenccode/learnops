"""FR-S-06, FR-S-09, FR-S-10, SEC-02, SEC-09: requesting, reading and downloading builds (design section 6).

`POST /api/packages/{id}/builds` asks for a build of the package's current version; `GET /api/builds/{id}`
and `GET /api/packages/{id}/builds` show them; `GET /api/builds/{id}/download` sends the `.mbz`. A mentor of
the course (or an administrator) may use them; a learner never may (EXT-07). A generated build is good only
when it restores (module rule 1): until the harness has reported, the file goes out named
`-not-restore-tested`, and a build the harness failed is not handed out.

The session, the course links and the store are small fakes here, so these tests need no database; the SQL
is in test_studio_builds_sql.py. Test data only: made-up issuer, users and courses.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from test_studio_packages_create import (
    HEADERS,
    SETTINGS_ENV,
    SessionsWithToken,
    as_user,
)
from test_studio_packages_web import (
    EMPTY_PACKAGE,
    HASH_A,
    LINK_A,
    LINK_B,
    PACKAGE_A,
    PACKAGE_B,
    UNKNOWN,
    WHEN,
    FakeLinks,
    FakePackages,
    log_stream,  # noqa: F401  (a fixture, used by name)
)

from studio import messages
from studio.build_store import HISTORY_PAGE, Build, BuildPage
from studio.builds_web import BuildSource
from studio.config import Settings
from studio.package_store import Author, Package, PackageStoreError
from studio.web import create_app

MBZ = b"pretend this is a Moodle backup file"
BUILD_PENDING = UUID(
    "8a8a8a8a-0000-4000-8000-000000000001"
)  # generated, not restore-tested
BUILD_PASSED = UUID("8a8a8a8a-0000-4000-8000-000000000002")
BUILD_RESTORE_FAILED = UUID("8a8a8a8a-0000-4000-8000-000000000003")
BUILD_QUEUED = UUID("8a8a8a8a-0000-4000-8000-000000000004")
BUILD_RUNNING = UUID("8a8a8a8a-0000-4000-8000-000000000005")
BUILD_FAILED = UUID("8a8a8a8a-0000-4000-8000-000000000006")
BUILD_OTHER_COURSE = UUID("8b8b8b8b-0000-4000-8000-000000000001")
NEW_BUILD = UUID("8c8c8c8c-0000-4000-8000-000000000001")
WHEN_TEXT = "2026-12-15T09:30:00Z"
JSON_HEADERS = {**HEADERS, "Content-Type": "application/json"}


def make_build(
    build_id: UUID,
    *,
    package_id: UUID = PACKAGE_A,
    link: str = LINK_A,
    number: int = 3,
    mode: str = "full",
    state: str = "generated",
    restore_state: str = "pending",
    reasons: tuple[str, ...] = (),
    restore_message: str | None = None,
) -> Build:
    generated = state == "generated"
    return Build(
        id=build_id,
        package_id=package_id,
        course_link_id=UUID(link),
        version_number=number,
        content_hash=HASH_A,
        mode=mode,
        state=state,
        restore_state=restore_state,
        reasons=reasons,
        restore_message=restore_message,
        size_bytes=len(MBZ) if generated else None,
        mbz_path=f"builds/{build_id}/cccccccccccccccc.mbz" if generated else None,
        mbz_sha256="c" * 64 if generated else None,
        created_at=WHEN,
        finished_at=WHEN if state in ("generated", "failed") else None,
    )


class BuildingPackages(FakePackages):
    """The read fake of the package tests, with builds."""

    def __init__(self) -> None:
        super().__init__()
        self.builds: dict[UUID, Build] = {
            BUILD_PENDING: make_build(BUILD_PENDING),
            BUILD_PASSED: make_build(BUILD_PASSED, restore_state="passed"),
            BUILD_RESTORE_FAILED: make_build(
                BUILD_RESTORE_FAILED,
                restore_state="failed",
                restore_message="Moodle refused the file.",
            ),
            BUILD_QUEUED: make_build(BUILD_QUEUED, state="queued"),
            BUILD_RUNNING: make_build(BUILD_RUNNING, state="running"),
            BUILD_FAILED: make_build(
                BUILD_FAILED,
                state="failed",
                reasons=("The package has an error in week 2.",),
            ),
            BUILD_OTHER_COURSE: make_build(
                BUILD_OTHER_COURSE, package_id=PACKAGE_B, link=LINK_B
            ),
        }
        self.requests: list[dict[str, object]] = []
        self.repeat: Build | None = None  # the build a repeat request is given back
        self.request_error: PackageStoreError | None = None
        self.read_error: PackageStoreError | None = None
        self.file_error: PackageStoreError | None = None
        self.built_in: list[Path] = []

    def request_build(
        self, package: Package, mode: str, author: Author, *, context_id: str
    ) -> tuple[Build, bool]:
        self.requests.append(
            {
                "package_id": package.id,
                "version": package.current.number if package.current else None,
                "mode": mode,
                "author": author,
                "context_id": context_id,
            }
        )
        if self.request_error:
            raise self.request_error
        if self.repeat is not None:
            return self.repeat, False
        made = make_build(
            NEW_BUILD,
            package_id=package.id,
            link=str(package.course_link_id),
            number=package.current.number if package.current else 1,
            mode=mode,
            state="queued",
        )
        self.builds[NEW_BUILD] = made
        return made, True

    def find_build(self, build_id: UUID) -> Build | None:
        self.calls.append(("find_build", build_id))
        if self.read_error:
            raise self.read_error
        return self.builds.get(build_id)

    def builds_of(
        self, package_id: UUID, *, before: UUID | None = None, limit: int = 50
    ) -> BuildPage:
        self.calls.append(("builds_of", package_id))
        if self.read_error:
            raise self.read_error
        found = [b for b in self.builds.values() if b.package_id == package_id]
        ordered = sorted(found, key=lambda b: str(b.id), reverse=True)
        if before is not None:
            ids = [b.id for b in ordered]
            if (
                before not in ids
            ):  # like the store: a cursor of another package is no cursor
                raise PackageStoreError("bad_cursor", messages.BUILD_BAD_CURSOR)
            ordered = ordered[ids.index(before) + 1 :]
        page = ordered[:limit]
        more = len(ordered) > limit
        return BuildPage(builds=page, next_before=page[-1].id if more else None)

    def export_build(self, build: Build, destination: Path) -> None:
        self.calls.append(("export_build", build.id))
        if self.file_error:
            raise self.file_error
        destination.write_bytes(MBZ)
        self.built_in.append(destination)


@pytest.fixture
def packages() -> BuildingPackages:
    return BuildingPackages()


@pytest.fixture
def links() -> FakeLinks:
    return FakeLinks()


def make_client(packages: Any, links: FakeLinks) -> TestClient:
    app = create_app(
        Settings.from_env(SETTINGS_ENV),
        sessions=SessionsWithToken(),
        course_links=links,
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client(
    packages: BuildingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> Iterator[TestClient]:
    yield make_client(packages, links)


def send(
    client: TestClient,
    method: str,
    url: str,
    who: str = "mentor-a",
    *,
    body: bytes | Iterator[bytes] | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    as_user(client, who)
    if method == "post":
        return client.post(
            url,
            content=b'{"mode": "full"}' if body is None else body,
            headers=JSON_HEADERS if headers is None else headers,
        )
    return client.get(url)


def request(client: TestClient, who: str = "mentor-a", **change: Any) -> Any:
    return send(client, "post", f"/api/packages/{PACKAGE_A}/builds", who, **change)


def one_build(client: TestClient, build_id: UUID, who: str = "mentor-a") -> Any:
    return send(client, "get", f"/api/builds/{build_id}", who)


def download(client: TestClient, build_id: UUID, who: str = "mentor-a") -> Any:
    return send(client, "get", f"/api/builds/{build_id}/download", who)


def history(
    client: TestClient,
    package: UUID | str = PACKAGE_A,
    who: str = "mentor-a",
    query: str = "",
) -> Any:
    return send(client, "get", f"/api/packages/{package}/builds{query}", who)


ROUTES = [
    ("post", f"/api/packages/{PACKAGE_A}/builds"),
    ("get", f"/api/packages/{PACKAGE_A}/builds"),
    ("get", f"/api/builds/{BUILD_PENDING}"),
    ("get", f"/api/builds/{BUILD_PENDING}/download"),
]


# -- who may use them ----------------------------------------------------------------------


@pytest.mark.parametrize(("method", "url"), ROUTES)
def test_no_session_is_a_401(client: TestClient, method: str, url: str) -> None:
    client.cookies.clear()
    response = (
        client.post(url, content=b'{"mode": "full"}', headers=JSON_HEADERS)
        if method == "post"
        else client.get(url)
    )
    assert response.status_code == 401


@pytest.mark.parametrize(("method", "url"), ROUTES)
def test_a_learner_is_refused_and_nothing_is_read_or_written(
    client: TestClient, packages: BuildingPackages, method: str, url: str
) -> None:
    response = send(client, method, url, "learner")
    assert response.status_code == 403
    assert response.json()["error"] == "not_allowed"  # EXT-07
    assert packages.calls == [] and packages.requests == []


@pytest.mark.parametrize(("method", "url"), ROUTES)
def test_a_mentor_of_another_course_is_refused(
    client: TestClient, packages: BuildingPackages, method: str, url: str
) -> None:
    response = send(
        client, method, url, "mentor-b"
    )  # course B, package and builds are A's
    assert response.status_code == 403
    assert packages.requests == []
    assert ("export_build", BUILD_PENDING) not in packages.calls


@pytest.mark.parametrize(
    ("method", "url", "status"),
    [
        ("post", f"/api/packages/{PACKAGE_B}/builds", 201),
        ("get", f"/api/packages/{PACKAGE_B}/builds", 200),
        ("get", f"/api/builds/{BUILD_OTHER_COURSE}", 200),
        ("get", f"/api/builds/{BUILD_OTHER_COURSE}/download", 200),
    ],
)
def test_an_administrator_reaches_any_course(
    client: TestClient, method: str, url: str, status: int
) -> None:
    assert send(client, method, url, "admin").status_code == status


@pytest.mark.parametrize(
    "url",
    [
        f"/api/packages/{UNKNOWN}/builds",
        "/api/packages/not-an-id/builds",
        f"/api/builds/{UNKNOWN}",
        "/api/builds/not-an-id",
        f"/api/builds/{UNKNOWN}/download",
    ],
)
def test_an_unknown_or_malformed_id_is_a_404(client: TestClient, url: str) -> None:
    assert send(client, "get", url).status_code == 404
    if url.endswith("/builds"):
        as_user(client, "mentor-a")
        posted = client.post(url, content=b'{"mode": "full"}', headers=JSON_HEADERS)
        assert posted.status_code == 404


def test_a_package_without_a_version_cannot_be_built(
    client: TestClient, packages: BuildingPackages
) -> None:
    response = send(
        client,
        "post",
        f"/api/packages/{EMPTY_PACKAGE}/builds",
        body=b'{"mode": "full"}',
    )
    assert response.status_code == 404
    assert packages.requests == []


# -- asking for a build --------------------------------------------------------------------


def test_a_mentor_asks_for_a_full_build_of_the_current_version(
    client: TestClient, packages: BuildingPackages
) -> None:
    response = request(client)
    assert response.status_code == 201
    view = response.json()
    assert view["id"] == str(NEW_BUILD)
    assert (view["state"], view["restore_state"], view["mode"]) == (
        "queued",
        "pending",
        "full",
    )
    assert view["version"] == 3 and view["package_id"] == str(PACKAGE_A)
    assert view["downloadable"] is False
    assert response.headers["cache-control"] == "no-store"
    [call] = packages.requests
    assert call["package_id"] == PACKAGE_A and call["version"] == 3
    assert call["mode"] == "full" and call["context_id"] == "42"
    assert isinstance(call["author"], Author)


def test_the_author_is_the_person_in_the_session(
    client: TestClient, packages: BuildingPackages
) -> None:
    request(client)
    [call] = packages.requests
    assert call["author"] == Author(iss="https://moodle.example.test", sub="user-7")


def test_a_repeat_request_returns_the_build_that_is_already_waiting(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.repeat = packages.builds[BUILD_QUEUED]
    response = request(client)
    assert response.status_code == 200
    assert response.json()["id"] == str(BUILD_QUEUED)


def test_sections_only_is_not_available_yet_and_nothing_is_asked_of_the_store(
    client: TestClient, packages: BuildingPackages
) -> None:
    response = request(client, body=b'{"mode": "sections-only"}')
    assert response.status_code == 400
    assert response.json()["error"] == "mode_not_available"
    assert packages.requests == []


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not json",
        b"[]",
        b"{}",
        b'{"mode": 5}',
        b'{"mode": "partial"}',
        b'{"mode": null}',
        b'{"mode": "FULL"}',
    ],
)
def test_a_body_without_a_known_mode_is_a_400(
    client: TestClient, packages: BuildingPackages, body: bytes
) -> None:
    response = request(client, body=body)
    assert response.status_code == 400
    assert response.json()["error"] == "bad_mode"
    assert packages.requests == []


def test_a_body_over_the_cap_is_a_413_and_a_chunked_one_a_411(
    client: TestClient, packages: BuildingPackages
) -> None:
    big = json.dumps({"mode": "full", "padding": "x" * 2000}).encode()
    assert request(client, body=big).status_code == 413
    chunked = request(client, body=iter([b'{"mode": "full"}']))
    assert chunked.status_code == 411
    assert packages.requests == []


def test_a_request_needs_the_csrf_token_and_origin_before_the_package_is_looked_up(
    client: TestClient, packages: BuildingPackages
) -> None:
    response = request(client, headers={"Content-Type": "application/json"})
    assert response.status_code == 403
    assert response.json()["error"] == "csrf_refused"
    assert packages.calls == [] and packages.requests == []
    wrong_origin = request(
        client, headers={**JSON_HEADERS, "Origin": "https://evil.example.test"}
    )
    assert wrong_origin.status_code == 403
    assert packages.requests == []


def test_an_audit_entry_that_cannot_be_written_is_a_503_that_says_nothing_was_queued(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.request_error = PackageStoreError(
        "audit_failed", messages.BUILD_AUDIT_FAILED
    )
    response = request(client)
    assert response.status_code == 503
    assert response.json()["error"] == "audit_failed"


def test_a_database_that_is_down_is_a_503(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.request_error = PackageStoreError(
        "database_unavailable", messages.BUILD_DATABASE_FAILED
    )
    assert request(client).status_code == 503
    assert one_build(client, BUILD_PENDING).status_code == 200
    packages.read_error = PackageStoreError(
        "database_unavailable", messages.BUILD_DATABASE_FAILED
    )
    assert one_build(client, BUILD_PENDING).status_code == 503
    assert history(client).status_code == 503


def test_without_a_store_that_builds_the_answer_is_a_503_that_names_the_fix(
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    for source in (
        None,
        FakePackages(),
    ):  # no store at all, and a store that only reads
        assert not isinstance(source, BuildSource)
        client = make_client(source, links)
        for method, url in ROUTES:
            response = send(client, method, url)
            assert response.status_code == 503, (method, url)
            assert response.json()["error"] == "packages_not_configured"


# -- reading builds ------------------------------------------------------------------------


def test_a_generated_build_is_shown_with_its_hashes_and_without_its_path(
    client: TestClient,
) -> None:
    response = one_build(client, BUILD_PENDING)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    view = response.json()
    assert view == {
        "id": str(BUILD_PENDING),
        "package_id": str(PACKAGE_A),
        "version": 3,
        "package_hash": HASH_A,
        "mode": "full",
        "state": "generated",
        "restore_state": "pending",
        "messages": [],
        "restore_message": None,
        "size_bytes": len(MBZ),
        "mbz_sha256": "c" * 64,
        "downloadable": True,
        "created_at": WHEN_TEXT,
        "finished_at": WHEN_TEXT,
    }
    assert "builds/" not in response.text and "mbz_path" not in response.text


@pytest.mark.parametrize(
    ("build_id", "state", "downloadable"),
    [
        (BUILD_QUEUED, "queued", False),
        (BUILD_RUNNING, "running", False),
        (BUILD_FAILED, "failed", False),
        (BUILD_RESTORE_FAILED, "generated", False),
        (BUILD_PASSED, "generated", True),
    ],
)
def test_the_view_says_whether_the_file_can_be_downloaded(
    client: TestClient, build_id: UUID, state: str, downloadable: bool
) -> None:
    view = one_build(client, build_id).json()
    assert view["state"] == state and view["downloadable"] is downloadable


def test_a_failed_build_shows_why_and_a_failed_restore_shows_the_harness_message(
    client: TestClient,
) -> None:
    assert one_build(client, BUILD_FAILED).json()["messages"] == [
        "The package has an error in week 2."
    ]
    restore = one_build(client, BUILD_RESTORE_FAILED).json()
    assert restore["restore_state"] == "failed"
    assert restore["restore_message"] == "Moodle refused the file."


def test_the_build_history_lists_only_that_package_and_no_path(
    client: TestClient,
) -> None:
    response = history(client)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    ids = [item["id"] for item in response.json()["builds"]]
    assert sorted(ids) == sorted(
        str(i)
        for i in (
            BUILD_PENDING,
            BUILD_PASSED,
            BUILD_RESTORE_FAILED,
            BUILD_QUEUED,
            BUILD_RUNNING,
            BUILD_FAILED,
        )
    )
    assert str(BUILD_OTHER_COURSE) not in ids
    assert "builds/" not in response.text
    assert response.json()["next_before"] is None  # six builds fit in a page


def test_a_package_without_builds_has_an_empty_history(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.builds.clear()
    assert history(client).json() == {"builds": [], "next_before": None}


def test_the_history_is_read_a_page_at_a_time_and_every_build_is_reached(
    client: TestClient,
) -> None:
    """FR-S-09 "any previous version": no build is out of reach (review of #471)."""
    seen: list[str] = []
    query = "?limit=4"
    pages = 0
    while True:
        body = history(client, query=query).json()
        seen += [item["id"] for item in body["builds"]]
        pages += 1
        assert len(body["builds"]) <= 4
        if body["next_before"] is None:
            break
        query = f"?limit=4&before={body['next_before']}"
    assert pages == 2
    assert len(seen) == len(set(seen)) == 6
    assert str(BUILD_OTHER_COURSE) not in seen


@pytest.mark.parametrize(
    "limit", ["0", "-1", "abc", "1.5", "", " 2", "201", "99999999999999999999"]
)
def test_a_page_size_that_is_not_a_whole_number_in_range_is_a_400(
    client: TestClient, packages: BuildingPackages, limit: str
) -> None:
    response = history(client, query=f"?limit={limit}")
    assert response.status_code == 400
    assert response.json()["error"] == "bad_limit"
    assert response.json()["message"] == messages.BUILD_BAD_LIMIT
    assert ("builds_of", PACKAGE_A) not in packages.calls


@pytest.mark.parametrize(
    "cursor",
    [
        "not-an-id",
        "",
        str(BUILD_PASSED).upper(),  # only the form the routes hand out
        f"{BUILD_PASSED}x",
        str(UNKNOWN),  # a well-formed id that is no build of this package
        str(BUILD_OTHER_COURSE),  # a build of another package
    ],
)
def test_a_cursor_that_is_not_a_build_of_this_package_is_a_400(
    client: TestClient, cursor: str
) -> None:
    response = history(client, query=f"?before={cursor}")
    assert response.status_code == 400
    assert response.json()["error"] == "bad_cursor"
    assert response.json()["message"] == messages.BUILD_BAD_CURSOR


def test_the_course_is_checked_before_the_query(
    client: TestClient, packages: BuildingPackages
) -> None:
    """A mentor of another course gets 403, not a hint about what a cursor or size would have been."""
    for query in ("?limit=abc", f"?before={BUILD_PASSED}", "?before=not-an-id"):
        response = history(client, query=query, who="mentor-b")
        assert response.status_code == 403
    assert ("builds_of", PACKAGE_A) not in packages.calls
    assert history(client, UNKNOWN, query="?limit=abc").status_code == 404


def test_the_default_page_is_the_size_the_store_is_given(
    client: TestClient, packages: BuildingPackages, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[int] = []
    original = packages.builds_of

    def spy(
        package_id: UUID, *, before: UUID | None = None, limit: int = 50
    ) -> BuildPage:
        seen.append(limit)
        return original(package_id, before=before, limit=limit)

    monkeypatch.setattr(packages, "builds_of", spy)
    history(client)
    history(client, query="?limit=7")
    assert seen == [HISTORY_PAGE, 7]


# -- downloading ---------------------------------------------------------------------------


def test_a_build_the_harness_has_not_tested_goes_out_named_not_restore_tested(
    client: TestClient,
) -> None:
    response = download(client, BUILD_PENDING)
    assert response.status_code == 200
    assert response.content == MBZ
    assert response.headers["cache-control"] == "no-store"
    disposition = response.headers["content-disposition"]
    assert 'filename="build-ai-assistant-v3-not-restore-tested.mbz"' in disposition


def test_a_build_that_restored_goes_out_with_a_plain_name(client: TestClient) -> None:
    response = download(client, BUILD_PASSED)
    assert response.status_code == 200 and response.content == MBZ
    assert (
        'filename="build-ai-assistant-v3.mbz"'
        in response.headers["content-disposition"]
    )


def test_a_build_that_failed_its_restore_is_refused_with_the_harness_message(
    client: TestClient, packages: BuildingPackages
) -> None:
    response = download(client, BUILD_RESTORE_FAILED)
    assert response.status_code == 409
    assert response.json()["error"] == "restore_failed"
    assert "Moodle refused the file." in response.json()["message"]
    assert ("export_build", BUILD_RESTORE_FAILED) not in packages.calls


@pytest.mark.parametrize(
    ("build_id", "code"),
    [
        (BUILD_QUEUED, "build_not_ready"),
        (BUILD_RUNNING, "build_not_ready"),
        (BUILD_FAILED, "build_failed"),
    ],
)
def test_a_build_without_a_file_is_a_409_that_says_what_to_do(
    client: TestClient, packages: BuildingPackages, build_id: UUID, code: str
) -> None:
    response = download(client, build_id)
    assert response.status_code == 409
    assert response.json()["error"] == code
    assert ("export_build", build_id) not in packages.calls


def test_a_failed_build_repeats_why_it_failed(client: TestClient) -> None:
    message = download(client, BUILD_FAILED).json()["message"]
    assert "The package has an error in week 2." in message


def test_a_file_that_no_longer_matches_its_hash_is_a_500_and_nothing_is_sent(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.file_error = PackageStoreError(
        "storage_failed", messages.BUILD_FILE_CHANGED
    )
    response = download(client, BUILD_PENDING)
    assert response.status_code == 500
    assert response.json()["error"] == "storage_failed"
    assert response.json()["message"] == messages.BUILD_FILE_CHANGED
    assert MBZ not in response.content


def test_a_file_that_cannot_be_read_is_a_503_that_says_to_try_again(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.file_error = PackageStoreError(
        "storage_failed", messages.BUILD_FILE_UNREADABLE
    )
    response = download(client, BUILD_PENDING)
    assert response.status_code == 503
    assert response.json()["error"] == "storage_failed"


def test_the_temporary_copy_is_removed_after_the_answer(
    client: TestClient, packages: BuildingPackages
) -> None:
    assert download(client, BUILD_PENDING).status_code == 200
    [copy] = packages.built_in
    assert not copy.exists() and not copy.parent.exists()


def test_the_temporary_copy_is_removed_when_the_copy_fails(
    client: TestClient, packages: BuildingPackages
) -> None:
    packages.file_error = PackageStoreError(
        "storage_failed", messages.BUILD_FILE_UNREADABLE
    )
    download(client, BUILD_PENDING)
    assert packages.built_in == []  # nothing was written, and no folder is left behind


def test_the_log_names_the_request_and_never_the_file(
    client: TestClient,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    download(client, BUILD_PENDING)
    request(client)
    text = log_stream.getvalue()
    assert "/api/builds/{build_id}/download" in text
    # The route template is logged, never the id in the address, the key of the file or its content.
    assert str(BUILD_PENDING) not in text and "cccccccccccccccc" not in text
    assert "pretend this is" not in text

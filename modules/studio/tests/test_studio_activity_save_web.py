"""FR-S-01, FR-S-02, FR-S-10, SEC-02, SEC-05, SEC-09: saving the text of one activity (design section 6).

`PUT /api/packages/{id}/activities/{idnumber}?base=<n>` takes the Markdown of one activity as the raw
body and stores a new version of the package in which only that activity's body file differs. The order
of the checks is part of the behaviour: session, role, CSRF token and Origin, the package and its course,
the version the author opened, the announced size, and only then is the body read.

The session, the course links and the package store are small fakes here, so these tests need no
database; the SQL is in test_studio_activity_sql.py. Test data only: the B8.2 sample course.
"""

from __future__ import annotations

import io
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import yaml
from fastapi.testclient import TestClient
from test_studio_packages_create import (
    BASE_URL,
    HEADERS,
    SETTINGS_ENV,
    CSRF,
    SessionsWithToken,
    as_user,
)
from test_studio_packages_web import (
    EMPTY_PACKAGE,
    LINK_A,
    PACKAGE_A,
    PACKAGE_B,
    UNKNOWN,
    FakeLinks,
    FakePackages,
    log_stream,  # noqa: F401  (a fixture, used by name)
    version,
)

from studio import messages
from studio.auth import AccessRefused  # noqa: F401
from studio.config import Settings
from studio.package_store import Author, Package, PackageStoreError, Version
from studio.package_zip import Limits, export_zip
from studio.preview_web import MAX_BODY_BYTES
from studio.web import create_app

B82 = (
    Path(__file__).resolve().parents[3] / "testdata" / "b8-2-sample-course" / "package"
)
GUIDE = "weeks/01-guide.md"
TEXT = "# Week 1\n\nA new first paragraph, with an accent: caf\u00e9.\n"


def package_zip(
    edit: Callable[[dict[str, Any]], None] | None = None,
    add: dict[str, bytes] | None = None,
) -> bytes:
    """The B8.2 package as a zip; `edit` may change its course.yaml and `add` adds files."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "package"
        import shutil

        shutil.copytree(B82, root)
        if edit is not None:
            document = yaml.safe_load(
                (root / "course.yaml").read_text(encoding="utf-8")
            )
            edit(document)
            (root / "course.yaml").write_text(
                yaml.safe_dump(document, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
        for name, data in (add or {}).items():
            (root / name).write_bytes(data)
        archive = Path(temp) / "package.zip"
        export_zip(root, archive)
        return archive.read_bytes()


def files_of(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as handle:
        return {
            info.filename: handle.read(info)
            for info in handle.infolist()
            if not info.is_dir()
        }


class SavingPackages(FakePackages):
    """The read fake of the other test file, with an export of a real zip and a save."""

    def __init__(self) -> None:
        super().__init__()
        self.zip_bytes = package_zip()
        self.exported_number = 3  # what the stored current version is called
        self.saved: list[dict[str, Any]] = []
        self.save_error: PackageStoreError | None = None
        self.save_returns = 4

    def export(self, found: Package, destination: Path) -> Version:
        self.calls.append(("export", found.id))
        self.destinations.append(destination)
        destination.write_bytes(self.zip_bytes)
        return version(found.id, number=self.exported_number)

    def save(
        self,
        course_link_id: UUID,
        package_id: UUID,
        folder: Path,
        author: Author,
        *,
        base_number: int,
        context_id: str,
        idnumber: str,
        limits: Limits | None = None,
    ) -> Version:
        files = {
            path.relative_to(folder).as_posix(): path.read_bytes()
            for path in folder.rglob("*")
            if path.is_file()
        }
        self.saved.append(
            {
                "course_link_id": course_link_id,
                "package_id": package_id,
                "folder": folder,
                "files": files,
                "author": author,
                "base_number": base_number,
                "context_id": context_id,
                "idnumber": idnumber,
                "limits": limits,
            }
        )
        if self.save_error:
            raise self.save_error
        return version(package_id, number=self.save_returns)


@pytest.fixture
def packages() -> SavingPackages:
    return SavingPackages()


@pytest.fixture
def links() -> FakeLinks:
    return FakeLinks()


def make_client(
    packages: FakePackages | None,
    links: FakeLinks,
    extra_env: dict[str, str] | None = None,
) -> TestClient:
    app = create_app(
        Settings.from_env({**SETTINGS_ENV, **(extra_env or {})}),
        sessions=SessionsWithToken(),
        course_links=links,
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client(
    packages: SavingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> Iterator[TestClient]:
    yield make_client(packages, links)


def put(
    client: TestClient,
    who: str = "mentor-a",
    *,
    package: object = PACKAGE_A,
    idnumber: str = "wk-01-guide",
    base: str | None = "3",
    content: bytes | Iterator[bytes] | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    as_user(client, who)
    url = f"/api/packages/{package}/activities/{idnumber}"
    if base is not None:
        url += f"?base={base}"
    return client.put(
        url,
        content=TEXT.encode("utf-8") if content is None else content,
        headers=HEADERS if headers is None else headers,
    )


def exports(packages: SavingPackages) -> list[object]:
    return [value for call, value in packages.calls if call == "export"]


# --- who may save (FR-S-10, SEC-02, EXT-07) ------------------------------------------------------


def test_without_a_session_nothing_is_saved(
    client: TestClient, packages: SavingPackages
) -> None:
    response = client.put(
        f"/api/packages/{PACKAGE_A}/activities/wk-01-guide?base=3",
        content=b"x",
        headers=HEADERS,
    )
    assert response.status_code == 401
    assert response.json()["error"] == "session_ended"
    assert packages.saved == [] and exports(packages) == []


def test_a_learner_is_refused_and_nothing_is_read_or_saved(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, "learner")
    assert response.status_code == 403
    assert response.json()["error"] == "not_allowed"
    assert packages.saved == [] and exports(packages) == []


def test_a_mentor_of_another_course_is_refused(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, "mentor-b")
    assert response.status_code == 403
    assert packages.saved == [] and exports(packages) == []


def test_an_unknown_package_and_a_malformed_id_are_a_404(
    client: TestClient, packages: SavingPackages
) -> None:
    assert put(client, package=UNKNOWN).status_code == 404
    assert put(client, package="not-a-uuid").status_code == 404
    assert put(client, package=str(PACKAGE_A).upper()).status_code == 404
    assert packages.saved == []


def test_a_package_without_a_version_is_a_404(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, package=EMPTY_PACKAGE, base="1")
    assert response.status_code == 404
    assert packages.saved == [] and exports(packages) == []


def test_a_package_of_another_course_is_a_403_for_a_mentor(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, "mentor-a", package=PACKAGE_B)
    assert response.status_code == 403
    assert packages.saved == []


# --- the CSRF token and the Origin (SEC-09) ------------------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": BASE_URL},  # no token
        {"X-LearnOps-CSRF": CSRF},  # no Origin
        {"X-LearnOps-CSRF": "x" * len(CSRF), "Origin": BASE_URL},  # wrong token
        {"X-LearnOps-CSRF": CSRF, "Origin": "https://evil.example.test"},
        {"X-LearnOps-CSRF": CSRF, "Origin": "null"},
        {},
    ],
)
def test_a_save_without_the_right_token_and_origin_is_refused(
    client: TestClient, packages: SavingPackages, headers: dict[str, str]
) -> None:
    response = put(client, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"] == "csrf_refused"
    assert packages.saved == [] and exports(packages) == []


def test_the_csrf_check_comes_before_the_package_is_looked_up(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, package=UNKNOWN, headers={})
    assert response.status_code == 403  # not 404: a forged request learns nothing
    assert response.json()["error"] == "csrf_refused"


def test_without_the_gateway_address_a_save_is_refused_with_the_setting_named(
    packages: SavingPackages,
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    client = TestClient(
        create_app(
            Settings.from_env({}),
            sessions=SessionsWithToken(),
            course_links=links,
            packages=packages,
        ),
        raise_server_exceptions=False,
    )
    response = put(client)
    assert response.status_code == 503
    assert response.json()["error"] == "gateway_url_not_set"
    assert packages.saved == []


# --- the version the author opened -----------------------------------------------------------------


@pytest.mark.parametrize(
    "base", [None, "", "0", "-1", "03", "x", "1.5", " 3", "3 ", "9" * 40, "٣"]
)
def test_a_missing_or_malformed_base_is_a_400(
    client: TestClient, packages: SavingPackages, base: str | None
) -> None:
    response = put(client, base=base)
    assert response.status_code == 400
    assert response.json()["error"] == "bad_base"
    assert packages.saved == [] and exports(packages) == []


def test_a_base_that_is_not_the_stored_version_is_a_409_and_nothing_is_saved(
    client: TestClient, packages: SavingPackages
) -> None:
    packages.exported_number = (
        5  # someone saved twice since the author opened version 3
    )
    response = put(client, base="3")
    assert response.status_code == 409
    assert response.json()["error"] == "version_conflict"
    assert response.json()["message"] == messages.STORE_CONFLICT
    assert packages.saved == []  # the text was not put on top of newer work


# --- the body: announced size, size and text (SEC-05) ---------------------------------------------


def test_a_body_that_does_not_say_how_large_it_is_is_a_411(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, content=iter([b"# one", b" two"]))  # sent in chunks
    assert response.status_code == 411
    assert response.json()["error"] == "length_required"
    assert packages.saved == [] and exports(packages) == []


def test_a_body_over_the_limit_is_a_413_and_is_not_read_or_saved(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, content=b"x" * (MAX_BODY_BYTES + 1))
    assert response.status_code == 413
    assert response.json()["error"] == "text_too_large"
    assert packages.saved == [] and exports(packages) == []


def test_a_body_exactly_at_the_limit_is_saved(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, content=b"x" * MAX_BODY_BYTES)
    assert response.status_code == 200
    assert len(packages.saved[0]["files"][GUIDE]) == MAX_BODY_BYTES


@pytest.mark.parametrize(
    "data", [b"\xff\xfe not utf-8", b"abc\x00def", "caf\u00e9".encode("latin-1")]
)
def test_a_body_that_is_not_clean_utf8_text_is_a_400(
    client: TestClient, packages: SavingPackages, data: bytes
) -> None:
    response = put(client, content=data)
    assert response.status_code == 400
    assert response.json()["error"] == "text_not_utf8"
    assert packages.saved == []


def test_a_body_longer_than_it_announced_is_still_capped(
    client: TestClient, packages: SavingPackages
) -> None:
    lying = {
        **HEADERS,
        "content-length": "10",
    }  # says 10 bytes, sends more than the cap
    response = put(client, content=b"x" * (MAX_BODY_BYTES + 1), headers=lying)
    assert response.status_code == 413
    assert response.json()["error"] == "text_too_large"
    assert packages.saved == []


# --- what is saved ----------------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["mentor-a", "admin"])
def test_a_mentor_and_an_administrator_save_one_activity_and_nothing_else_changes(
    client: TestClient, packages: SavingPackages, who: str
) -> None:
    response = put(client, who)
    assert response.status_code == 200
    answer = response.json()
    assert answer["package_id"] == str(PACKAGE_A)
    assert answer["version"]["number"] == 4
    assert answer["changed"] is True
    assert response.headers["cache-control"] == "no-store"
    (call,) = packages.saved
    assert call["course_link_id"] == UUID(LINK_A)  # the course of the launch
    assert call["package_id"] == PACKAGE_A
    assert call["base_number"] == 3
    assert call["context_id"] == "42"
    assert call["idnumber"] == "wk-01-guide"
    assert call["author"].iss == "https://moodle.example.test"
    assert call["files"][GUIDE] == TEXT.encode("utf-8")
    original = files_of(packages.zip_bytes)
    assert {k: v for k, v in call["files"].items() if k != GUIDE} == {
        k: v for k, v in original.items() if k != GUIDE
    }
    assert call["files"][GUIDE] != original[GUIDE]  # the test would be empty otherwise


def test_text_is_stored_as_it_was_sent_line_endings_and_a_missing_last_newline_too(
    client: TestClient, packages: SavingPackages
) -> None:
    sent = "line one\r\nline two\r\n\r\nno newline at the end".encode("utf-8")
    assert put(client, content=sent).status_code == 200
    assert packages.saved[0]["files"][GUIDE] == sent


def test_a_save_that_changed_nothing_says_so(
    client: TestClient, packages: SavingPackages
) -> None:
    packages.save_returns = 3  # the store found the text identical and kept version 3
    answer = put(client).json()
    assert answer["version"]["number"] == 3
    assert answer["changed"] is False


def test_the_answer_holds_no_author_no_storage_path_and_no_course_link(
    client: TestClient,
) -> None:
    text = put(client).text
    assert "author" not in text and "storage" not in text and LINK_A not in text
    assert "sub" not in text


def test_the_unpacked_folder_is_gone_afterwards_and_when_the_save_fails(
    client: TestClient, packages: SavingPackages
) -> None:
    put(client)
    packages.save_error = PackageStoreError("audit_failed", messages.STORE_AUDIT_FAILED)
    put(client)
    assert len(packages.saved) == 2
    for call in packages.saved:
        assert isinstance(call["folder"], Path) and not call["folder"].exists()
    for destination in packages.destinations:
        assert not destination.exists()


@pytest.mark.parametrize(
    ("code", "status"),
    [
        ("version_conflict", 409),
        ("not_found", 404),
        ("audit_failed", 503),
        ("database_unavailable", 503),
        ("storage_failed", 503),
        ("read_failed", 500),
    ],
)
def test_a_store_error_becomes_its_status_and_its_sentence(
    client: TestClient, packages: SavingPackages, code: str, status: int
) -> None:
    packages.save_error = PackageStoreError(code, "A sentence that says what to do.")
    response = put(client)
    assert response.status_code == status
    assert response.json()["error"] == code
    assert response.json()["message"] == "A sentence that says what to do."


def test_an_error_code_this_version_does_not_know_is_a_general_500(
    client: TestClient, packages: SavingPackages
) -> None:
    packages.save_error = PackageStoreError("surprise", "db at 10.0.0.5 says no")
    response = put(client)
    assert response.status_code == 500
    assert "10.0.0.5" not in response.text


def test_a_service_that_cannot_save_says_which_settings_are_missing(
    links: FakeLinks,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    client = make_client(FakePackages(), links)  # a store that can only read
    response = put(client)
    assert response.status_code == 503
    assert response.json()["error"] == "packages_not_configured"


# --- which activity: by idnumber, never by position or name ---------------------------------------


def test_an_idnumber_that_is_not_in_the_package_is_a_404(
    client: TestClient, packages: SavingPackages
) -> None:
    response = put(client, idnumber="wk-09-guide")
    assert response.status_code == 404
    assert response.json()["error"] == "activity_not_found"
    assert packages.saved == []


def test_a_title_or_a_position_is_not_an_idnumber(
    client: TestClient, packages: SavingPackages
) -> None:
    assert put(client, idnumber="Week 1 guide").status_code == 404
    assert put(client, idnumber="0").status_code == 404
    assert put(client, idnumber="weeks%2F01-guide.md").status_code == 404
    assert packages.saved == []


@pytest.mark.parametrize("idnumber", ["final-project", "course-feedback"])
def test_a_protected_item_is_refused_before_the_package_is_even_read(
    client: TestClient, packages: SavingPackages, idnumber: str
) -> None:
    response = put(client, idnumber=idnumber)
    assert response.status_code == 403
    assert response.json()["error"] == "activity_protected"  # PRD B1.4, never changed
    assert packages.saved == [] and exports(packages) == []


SITE_PROTECTED = {"STUDIO_PROTECTED_IDNUMBERS": "capstone-gate, wk-99"}


@pytest.mark.parametrize("idnumber", ["capstone-gate", "wk-99"])
def test_an_item_the_site_protects_is_refused_like_the_two_defaults(
    packages: SavingPackages, links: FakeLinks, idnumber: str
) -> None:
    # STUDIO_PROTECTED_IDNUMBERS adds to the two defaults (PRD B1.4); the save refuses them the
    # same way, before the package is read, even when the package has no such activity.
    client = make_client(packages, links, SITE_PROTECTED)
    response = put(client, idnumber=idnumber)
    assert response.status_code == 403
    assert response.json()["error"] == "activity_protected"
    assert packages.saved == [] and exports(packages) == []


@pytest.mark.parametrize("idnumber", ["final-project", "course-feedback"])
def test_the_two_defaults_stay_protected_when_the_site_adds_more(
    packages: SavingPackages, links: FakeLinks, idnumber: str
) -> None:
    client = make_client(packages, links, SITE_PROTECTED)
    response = put(client, idnumber=idnumber)
    assert response.status_code == 403
    assert response.json()["error"] == "activity_protected"
    assert packages.saved == []


def test_an_item_the_site_does_not_protect_is_still_saved(
    packages: SavingPackages, links: FakeLinks
) -> None:
    client = make_client(packages, links, SITE_PROTECTED)
    response = put(client)  # wk-01-guide
    assert response.status_code == 200
    assert len(packages.saved) == 1


def test_an_activity_without_a_body_file_is_a_409_and_is_not_given_one(
    client: TestClient, packages: SavingPackages
) -> None:
    def drop_body(document: dict[str, Any]) -> None:
        del document["sections"][0]["activities"][0]["body"]

    packages.zip_bytes = package_zip(drop_body)
    response = put(client)
    assert response.status_code == 409
    assert response.json()["error"] == "activity_no_body"
    assert packages.saved == []


def test_two_activities_with_one_idnumber_are_refused_not_guessed(
    client: TestClient, packages: SavingPackages
) -> None:
    def duplicate(document: dict[str, Any]) -> None:
        document["sections"][1]["activities"][0]["idnumber"] = "wk-01-guide"

    packages.zip_bytes = package_zip(duplicate)
    response = put(client)
    assert response.status_code == 422
    assert response.json()["error"] == "activity_ambiguous"
    assert packages.saved == []


def test_a_body_file_shared_by_two_activities_is_refused_so_one_edit_cannot_change_two(
    client: TestClient, packages: SavingPackages
) -> None:
    def share(document: dict[str, Any]) -> None:
        document["sections"][0]["activities"][1]["body"] = GUIDE

    packages.zip_bytes = package_zip(share)
    response = put(client)
    assert response.status_code == 422
    assert response.json()["error"] == "body_shared"
    assert packages.saved == []


@pytest.mark.parametrize(
    "body",
    [
        "../escape.md",
        "weeks/../../escape.md",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "weeks\\01-guide.md",
        "course.yaml",
        "weeks",
    ],
)
def test_a_body_path_that_leaves_the_package_or_is_the_course_file_is_refused(
    client: TestClient, packages: SavingPackages, body: str
) -> None:
    def point(document: dict[str, Any]) -> None:
        document["sections"][0]["activities"][0]["body"] = body

    packages.zip_bytes = package_zip(point)
    response = put(client)
    assert response.status_code == 422
    assert response.json()["error"] in ("body_path_unsafe", "body_missing")
    assert packages.saved == []


def test_a_body_file_that_is_not_in_the_package_is_refused_and_not_created(
    client: TestClient, packages: SavingPackages
) -> None:
    def point(document: dict[str, Any]) -> None:
        document["sections"][0]["activities"][0]["body"] = "weeks/99-missing.md"

    packages.zip_bytes = package_zip(point)
    response = put(client)
    assert response.status_code == 422
    assert response.json()["error"] == "body_missing"
    assert packages.saved == []


def test_a_stored_zip_that_cannot_be_read_is_a_422_with_what_to_do(
    client: TestClient, packages: SavingPackages
) -> None:
    packages.zip_bytes = b"this is not a zip"
    response = put(client)
    assert response.status_code == 422
    assert response.json()["message"]
    assert packages.saved == []


def test_a_course_file_that_is_not_usable_is_refused_by_the_same_reader_as_the_preview(
    client: TestClient, packages: SavingPackages
) -> None:
    packages.zip_bytes = package_zip(lambda document: document.pop("sections"))
    response = put(client)
    assert response.status_code == 422
    assert response.json()["error"] == "package_unreadable"
    assert packages.saved == []

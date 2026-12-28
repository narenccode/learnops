"""SEC-02, SEC-09: the check the proxy makes before every request under /uploads/."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, Principal
from video.config import Settings
from video.web import create_app

from upload_fakes import (
    ADMIN,
    BASE,
    COOKIE,
    CSRF,
    FOREIGN_ADMIN,
    LESSON,
    MENTOR,
    OTHER_MENTOR,
    FakeUploads,
    Sessions,
    metadata,
)

TUS = "a" * 32


class Lessons:
    def list(self, who: Principal) -> list[dict[str, object]]:
        return []

    def get(self, who: Principal, lesson_id: str) -> None:
        return None

    def retry(self, who: Principal, lesson_id: str) -> bool:
        return False


def ask(
    who: Principal = MENTOR,
    method: str = "POST",
    uri: str = "/uploads/",
    cookie: bool = True,
    csrf: bool = True,
    uploads: FakeUploads | None = None,
    lesson: str = LESSON,
    root_path: str = "",
) -> int:
    uploads = uploads or FakeUploads()
    app = create_app(
        Settings.from_env({}), status=(Sessions(who), Lessons(), BASE), uploads=uploads
    )
    client = TestClient(app, base_url="https://testserver", root_path=root_path)
    if cookie:
        client.cookies.set(SESSION_COOKIE, COOKIE)
    headers = {"X-Original-Method": method, "X-Original-URI": uri}
    headers["Upload-Metadata"] = metadata(lesson=lesson, filename="a.mp4")
    if csrf:
        headers |= CSRF
    return client.get("/uploads-auth", headers=headers).status_code


def with_upload() -> FakeUploads:
    uploads = FakeUploads()
    uploads.start(MENTOR, LESSON, "main", 10, TUS)
    return uploads


def test_a_mentor_may_start_an_upload_in_their_course() -> None:
    assert ask() == 204


@pytest.mark.parametrize("who", [OTHER_MENTOR, FOREIGN_ADMIN])
def test_another_course_or_platform_may_not(who: Principal) -> None:
    assert ask(who) == 403


def test_an_administrator_of_the_platform_may() -> None:
    assert ask(ADMIN) == 204


def test_no_session_is_401_and_a_foreign_page_is_403() -> None:
    assert ask(cookie=False) == 401
    assert ask(csrf=False) == 403
    assert (
        ask(method="PATCH", csrf=False, uploads=with_upload(), uri=f"/uploads/{TUS}")
        == 403
    )


@pytest.mark.parametrize("method", ["HEAD", "PATCH", "DELETE"])
def test_the_owner_may_resume_look_at_or_stop_their_upload(method: str) -> None:
    assert ask(method=method, uri=f"/uploads/{TUS}", uploads=with_upload()) == 204


@pytest.mark.parametrize("who", [OTHER_MENTOR, FOREIGN_ADMIN])
def test_someone_elses_upload_looks_like_no_upload(who: Principal) -> None:
    assert ask(who, "HEAD", f"/uploads/{TUS}", uploads=with_upload()) == 403
    assert ask(who, "HEAD", "/uploads/" + "b" * 32, uploads=with_upload()) == 403


def test_an_administrator_may_resume_any_upload_of_the_platform() -> None:
    assert ask(ADMIN, "PATCH", f"/uploads/{TUS}", uploads=with_upload()) == 204


@pytest.mark.parametrize(
    "uri", ["/uploads/", "/uploads/..%2F", "/uploads/x?y=1", "/other"]
)
def test_an_odd_path_is_not_an_upload(uri: str) -> None:
    assert ask(method="HEAD", uri=uri, uploads=with_upload()) == 403


@pytest.mark.parametrize("method", ["GET", "OPTIONS", "PUT", ""])
def test_other_methods_are_refused(method: str) -> None:
    assert ask(method=method, uploads=with_upload()) == 403


@pytest.mark.parametrize("odd", ["a" * 31, "a" * 33, "A" * 32, "g" * 32])
def test_only_a_32_character_lowercase_hex_id_is_looked_up(odd: str) -> None:
    uploads = FakeUploads()
    uploads.start(MENTOR, LESSON, "main", 10, odd)  # exists, but is not a possible id
    assert ask(method="HEAD", uri=f"/uploads/{odd}", uploads=uploads) == 403


@pytest.mark.parametrize("method", ["HEAD", "PATCH", "DELETE"])
def test_behind_a_prefix_the_owner_may_resume_look_at_or_stop_their_upload(
    method: str,
) -> None:
    # The proxy serves Video under /video and sends the browser's own address in X-Original-URI.
    uri = f"/video/uploads/{TUS}"
    assert ask(method=method, uri=uri, uploads=with_upload(), root_path="/video") == 204
    assert ask(uri="/video/uploads/", root_path="/video") == 204  # starting one


@pytest.mark.parametrize("who", [OTHER_MENTOR, FOREIGN_ADMIN])
def test_behind_a_prefix_someone_elses_upload_still_looks_like_no_upload(
    who: Principal,
) -> None:
    uri = f"/video/uploads/{TUS}"
    assert ask(who, "HEAD", uri, uploads=with_upload(), root_path="/video") == 403


def test_the_prefix_is_part_of_the_address_that_is_checked() -> None:
    # With a prefix set, the address without it is not an upload; with none set, a prefixed one is not.
    bare = f"/uploads/{TUS}"
    assert (
        ask(method="HEAD", uri=bare, uploads=with_upload(), root_path="/video") == 403
    )
    assert ask(method="HEAD", uri=f"/video{bare}", uploads=with_upload()) == 403

"""FR-V-02, SEC-02, SEC-09: `POST /lessons` takes the course from the session, never from the form."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from lti.gateway.csrf import csrf_token
from video.config import Settings
from video.lessons import messages
from video.lessons.names import FormError, LessonNames
from video.web import create_app

BASE = "https://gateway.invalid"
MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)
HEADERS = {"X-LearnOps-CSRF": csrf_token("abc"), "Origin": BASE}
FORM = {
    "module_number": 1,
    "module_title": "Basics",
    "lesson_number": 2,
    "lesson_title": "Welcome & Setup",
}


class Sessions:
    def __init__(self, refuse: bool = False) -> None:
        self.refuse = refuse

    def session(self, cookie: str) -> Principal:
        if self.refuse:
            raise AccessRefused(401, "session_ended", "ended")
        return MENTOR


class Lessons:
    def list(self, who: Principal) -> list[dict[str, Any]]:
        return []

    def get(self, who: Principal, lesson_id: str) -> None:
        return None

    def retry(self, who: Principal, lesson_id: str) -> bool:
        return False


class Form:
    def __init__(
        self, shortname: str | None = "Intro to Git", exists: bool = False
    ) -> None:
        self.shortname, self.exists = shortname, exists
        self.created: list[tuple[Principal, LessonNames]] = []

    def course_shortname(self, who: Principal) -> str | None:
        return self.shortname

    def create(self, who: Principal, names: LessonNames) -> str:
        if self.exists:
            raise FormError(messages.LESSON_EXISTS)
        self.created.append((who, names))
        return "11111111-1111-1111-1111-111111111111"


def post(
    form: Form,
    body: Any = FORM,
    headers: dict[str, str] | None = None,
    refuse: bool = False,
    cookie: bool = True,
) -> Any:
    app = create_app(
        Settings.from_env({}), status=(Sessions(refuse), Lessons(), BASE), form=form
    )
    client = TestClient(app, base_url="https://testserver")
    if cookie:
        client.cookies.set(SESSION_COOKIE, "abc")
    send = HEADERS if headers is None else headers
    return client.post("/lessons", json=body, headers=send)


def test_a_lesson_is_created_in_the_sessions_course_with_folder_names() -> None:
    form = Form()
    answer = post(form)
    assert answer.status_code == 201
    assert answer.json() == {
        "id": "11111111-1111-1111-1111-111111111111",
        "lesson": "01-basics/02-welcome-setup",
        "folder": "courses/intro-to-git/01-basics/02-welcome-setup",
    }
    assert answer.headers["cache-control"] == "no-store"
    assert form.created[0][0] == MENTOR


def test_a_course_in_the_form_is_ignored() -> None:
    form = Form()
    post(
        form,
        {**FORM, "course": "other-course", "course_slug": "other", "context_id": "99"},
    )
    assert form.created[0][1].course_slug == "intro-to-git"


@pytest.mark.parametrize(
    "change",
    [
        {"module_number": 0},
        {"module_number": 100},
        {"module_number": True},
        {"lesson_number": "2"},
        {"lesson_title": "   "},
        {"lesson_title": "\u202eevil"},
        {"module_title": "日本語"},
        {"module_title": 5},
    ],
)
def test_a_bad_form_creates_nothing_and_says_what_to_fix(
    change: dict[str, Any],
) -> None:
    form = Form()
    answer = post(form, {**FORM, **change})
    assert answer.status_code == 422 and answer.json()["error"] == "form"
    assert not form.created


def test_a_body_that_is_not_an_object_or_not_json_is_refused() -> None:
    assert post(Form(), ["x"]).status_code == 422
    app = create_app(
        Settings.from_env({}), status=(Sessions(), Lessons(), BASE), form=Form()
    )
    client = TestClient(app, base_url="https://testserver")
    client.cookies.set(SESSION_COOKIE, "abc")
    assert client.post("/lessons", content=b"nope", headers=HEADERS).status_code == 422


def test_a_second_lesson_with_the_same_place_is_a_409() -> None:
    answer = post(Form(exists=True))
    assert answer.status_code == 409 and answer.json()["error"] == "lesson_exists"


def test_a_course_with_no_name_on_file_says_what_to_do() -> None:
    answer = post(Form(shortname=None))
    assert (
        answer.status_code == 409
        and answer.json()["message"] == messages.COURSE_NOT_LINKED
    )


def test_a_name_with_no_english_letters_cannot_name_the_course_folder() -> None:
    assert post(Form(shortname="日本語")).status_code == 422


def test_no_session_is_401_and_a_foreign_page_is_403() -> None:
    form = Form()
    assert post(form, cookie=False).status_code == 401
    assert post(form, refuse=True).status_code == 401
    assert post(form, headers={}).status_code == 403
    assert (
        post(form, headers={**HEADERS, "Origin": "https://evil.invalid"}).status_code
        == 403
    )
    assert not form.created

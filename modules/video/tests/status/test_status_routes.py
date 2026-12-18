"""FR-V-10: who may see and retry a course's lessons. Fake gateway and store."""

import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from lti.gateway.csrf import csrf_token
from video.config import Settings
from video.web import create_app

MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)
BASE = "https://gateway.invalid"
LESSON_ID = "11111111-1111-1111-1111-111111111111"
LESSON = {
    "id": LESSON_ID,
    "lesson": "01-basics/01-welcome",
    "title": "Welcome",
    "state": "failed",
    "current_step": None,
    "failed_step": "transcribe",
    "error": "No speech. Try again.",
}
# Not hex: a random request id is hex and could contain the text, which made the log test flaky.
COOKIE = "session-cookie-zq"
TOKEN = csrf_token(COOKIE)  # the token of the session cookie the test client sends
HEADER = {"X-LearnOps-CSRF": TOKEN, "Origin": BASE}


class Sessions:
    def __init__(self, refuse: AccessRefused | None = None) -> None:
        self.refuse = refuse

    def session(self, cookie: str) -> Principal:
        if self.refuse:
            raise self.refuse
        return MENTOR


class Lessons:
    def __init__(self, failed: bool = True) -> None:
        self.failed = failed
        self.asked: list[tuple[Any, ...]] = []
        self.retried: list[str] = []
        self.looked_up: list[str] = []

    def list(self, who: Principal) -> list[dict[str, Any]]:
        self.asked.append(("list", who))
        return [LESSON]

    def get(self, who: Principal, lesson_id: str) -> dict[str, Any] | None:
        self.looked_up.append(lesson_id)
        return {**LESSON, "steps": []} if lesson_id == LESSON_ID else None

    def retry(self, who: Principal, lesson_id: str) -> bool:
        if self.failed:
            self.retried.append(lesson_id)
        return self.failed


def client(
    lessons: Lessons, sessions: Sessions | None = None, cookie: bool = True
) -> TestClient:
    app = create_app(
        Settings.from_env({}), status=(sessions or Sessions(), lessons, BASE)
    )
    made = TestClient(app, base_url="https://testserver")
    if cookie:
        made.cookies.set(SESSION_COOKIE, COOKIE)
    return made


def test_the_list_is_for_the_sessions_course_and_is_not_cached() -> None:
    lessons = Lessons()
    answer = client(lessons).get("/lessons")
    assert answer.status_code == 200 and answer.json() == {"lessons": [LESSON]}
    assert answer.headers["cache-control"] == "no-store"
    assert lessons.asked == [("list", MENTOR)]


def test_one_lesson_has_its_steps_and_an_unknown_one_is_404() -> None:
    api = client(Lessons())
    assert api.get(f"/lessons/{LESSON_ID}").json()["steps"] == []
    for other in ("22222222-2222-2222-2222-222222222222", "not-an-id"):
        assert api.get(f"/lessons/{other}").status_code == 404


def test_without_a_cookie_nothing_is_read() -> None:
    lessons = Lessons()
    answer = client(lessons, cookie=False).get("/lessons")
    assert answer.status_code == 401 and lessons.asked == []
    assert "Moodle" in answer.json()["message"]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "session_ended"),
        (403, "not_allowed"),
        (403, "session_wrong_tool"),
        (503, "gateway_unavailable"),
        (503, "gateway_not_set_up"),
        (503, "gateway_bad_answer"),
    ],
)
def test_a_refused_session_reads_nothing(status: int, code: str) -> None:
    lessons = Lessons()
    answer = client(
        lessons, Sessions(AccessRefused(status, code, "Open it from Moodle."))
    ).get("/lessons")
    assert (answer.status_code, answer.json()["error"]) == (status, code)
    assert lessons.asked == []


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": BASE},
        {**HEADER, "X-LearnOps-CSRF": "another-token"},
        {**HEADER, "Origin": "https://elsewhere.invalid"},
        {"X-LearnOps-CSRF": TOKEN},
        {**HEADER, "X-LearnOps-CSRF": csrf_token("another-session")},
    ],
)
def test_a_retry_that_did_not_come_from_our_page_is_refused(
    headers: dict[str, str],
) -> None:
    lessons = Lessons()
    answer = client(lessons).post(f"/lessons/{LESSON_ID}/retry", headers=headers)
    assert answer.status_code == 403 and lessons.retried == []


def test_a_failed_lesson_can_be_retried_from_the_page() -> None:
    lessons = Lessons()
    api = client(lessons)
    assert api.post(f"/lessons/{LESSON_ID}/retry", headers=HEADER).status_code == 202
    assert lessons.retried == [LESSON_ID]


def test_a_lesson_that_has_not_failed_is_not_retried() -> None:
    api = client(Lessons(failed=False))
    assert api.post(f"/lessons/{LESSON_ID}/retry", headers=HEADER).status_code == 409


def test_without_the_settings_there_are_no_lesson_routes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VIDEO_LTI_GATEWAY_URL", raising=False)
    api = TestClient(create_app(Settings.from_env({})))
    assert (
        api.get("/lessons").status_code == 404 and api.get("/health").status_code == 200
    )


def test_the_request_log_names_the_user_and_course_and_never_the_cookie() -> None:
    records: list[Any] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    api = client(Lessons())
    handler, logger = Keep(), logging.getLogger("video.web")
    logger.addHandler(handler)
    previous = logger.level
    logger.setLevel(logging.INFO)
    try:
        api.get("/lessons")
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)
    record = [r for r in records if r.getMessage() == "request"][-1]
    assert (record.user, record.course) == ("7", "42")
    assert COOKIE not in json.dumps({k: str(v) for k, v in record.__dict__.items()})


@pytest.mark.parametrize("bad", ["not-an-id", "{%s}" % LESSON_ID, LESSON_ID + "x"])
def test_a_badly_shaped_id_never_reaches_the_store(bad: str) -> None:
    lessons = Lessons()
    api = client(lessons)
    assert api.get(f"/lessons/{bad}").status_code == 404
    assert api.post(f"/lessons/{bad}/retry", headers=HEADER).status_code == 404
    assert lessons.looked_up == [] and lessons.retried == []

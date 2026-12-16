"""FR-V-05, FR-V-11, FR-V-13, C-09: the review routes. Fake gateway and fake review; test data only."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from lti.gateway.csrf import csrf_token
from video.config import Settings
from video.review.routes import Refusal
from video.web import create_app

BASE = "https://gateway.invalid"
ID = "11111111-1111-1111-1111-111111111111"
HEADER = {"X-LearnOps-CSRF": csrf_token("abc"), "Origin": BASE}
MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)
ADMIN = Principal("https://moodle.invalid", "1", "administrator", "42", None)


class Sessions:
    def __init__(self, who: Principal = MENTOR) -> None:
        self.who = who

    def session(self, cookie: str) -> Principal:
        if cookie != "abc":
            raise AccessRefused(401, "session_ended", "Open Video again.")
        return self.who


class Lessons:
    def list(self, who: Principal) -> list[dict[str, Any]]:
        return []

    def get(self, who: Principal, lesson_id: str) -> None:
        return None

    def retry(self, who: Principal, lesson_id: str) -> bool:
        return False


class Review:
    def __init__(self, refuse: Refusal | None = None) -> None:
        self.refuse = refuse
        self.calls: list[tuple[Any, ...]] = []

    def _do(self, *call: Any) -> None:
        self.calls.append(call)
        if self.refuse:
            raise self.refuse

    def edit_titles(self, who: Principal, lesson_id: str, titles: list[str]) -> int:
        self._do("titles", who.context_id, lesson_id, titles)
        return len(titles)

    def snippet(self, who: Principal, lesson_id: str) -> dict[str, str]:
        self._do("snippet", lesson_id)
        return {"path": "courses/a/b/c", "html": "<video></video>"}

    def approve(self, who: Principal, lesson_id: str) -> None:
        self._do("approve", lesson_id)

    def discard_pending(self, who: Principal, lesson_id: str) -> None:
        self._do("discard", lesson_id)

    def reprocess(self, who: Principal, lesson_id: str) -> None:
        self._do("reprocess", lesson_id)


def client(review: Review, who: Principal = MENTOR, cookie: bool = True) -> TestClient:
    app = create_app(
        Settings.from_env({}), status=(Sessions(who), Lessons(), BASE), review=review
    )
    made = TestClient(app, base_url="https://testserver")
    if cookie:
        made.cookies.set(SESSION_COOKIE, "abc")
    return made


CHANGES = [
    ("patch", f"/lessons/{ID}/chapters", {"titles": ["A", "B"]}),
    ("post", f"/lessons/{ID}/approve", None),
    ("post", f"/lessons/{ID}/discard-pending", None),
    ("post", f"/lessons/{ID}/reprocess", None),
]


@pytest.mark.parametrize(("method", "path", "body"), CHANGES)
def test_a_change_without_the_csrf_header_is_refused_and_nothing_runs(
    method: str, path: str, body: Any
) -> None:
    review = Review()
    answer = client(review, ADMIN).request(method, path, json=body)
    assert answer.status_code == 403 and answer.json()["error"] == "not_from_the_page"
    assert review.calls == []


@pytest.mark.parametrize(
    ("method", "path", "body"), [*CHANGES, ("get", f"/lessons/{ID}/snippet", None)]
)
def test_no_session_is_a_401(method: str, path: str, body: Any) -> None:
    answer = client(Review(), cookie=False).request(
        method, path, json=body, headers=HEADER
    )
    assert answer.status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"), [*CHANGES, ("get", f"/lessons/{ID}/snippet", None)]
)
def test_an_id_that_is_not_a_uuid_is_not_found_and_nothing_runs(
    method: str, path: str, body: Any
) -> None:
    review = Review()
    path = path.replace(ID, "not-an-id")
    answer = client(review, ADMIN).request(method, path, json=body, headers=HEADER)
    assert answer.status_code == 404 and review.calls == []


def test_titles_are_sent_for_the_sessions_course_and_the_count_is_returned() -> None:
    review = Review()
    answer = client(review).patch(
        f"/lessons/{ID}/chapters", json={"titles": ["A", "B"]}, headers=HEADER
    )
    assert answer.status_code == 200 and answer.json() == {"changed": 2}
    assert review.calls == [("titles", "42", ID, ["A", "B"])]
    assert answer.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("body", [None, [], {"titles": "x"}, {"titles": [1]}, {}])
def test_titles_in_the_wrong_shape_are_a_422(body: Any) -> None:
    review = Review()
    answer = client(review).patch(f"/lessons/{ID}/chapters", json=body, headers=HEADER)
    assert answer.status_code == 422 and review.calls == []


def test_a_refusal_keeps_its_status_code_and_words() -> None:
    review = Review(Refusal(409, "snippet_refused", "This lesson is an AI draft."))
    answer = client(review).get(f"/lessons/{ID}/snippet")
    assert answer.status_code == 409
    assert answer.json() == {
        "error": "snippet_refused",
        "message": "This lesson is an AI draft.",
    }


def test_the_snippet_needs_no_csrf_header_because_it_changes_nothing() -> None:
    answer = client(Review()).get(f"/lessons/{ID}/snippet")
    assert answer.status_code == 200 and answer.json()["path"] == "courses/a/b/c"


def test_approve_and_discard_run_for_a_mentor() -> None:
    review = Review()
    made = client(review)
    assert made.post(f"/lessons/{ID}/approve", headers=HEADER).json() == {
        "review": "approved"
    }
    assert made.post(f"/lessons/{ID}/discard-pending", headers=HEADER).json() == {
        "discarded": True
    }
    assert [c[0] for c in review.calls] == ["approve", "discard"]


def test_reprocess_is_for_an_administrator_only() -> None:
    review = Review()
    answer = client(review, MENTOR).post(f"/lessons/{ID}/reprocess", headers=HEADER)
    assert answer.status_code == 403 and answer.json()["error"] == "admin_only"
    assert review.calls == []
    answer = client(review, ADMIN).post(f"/lessons/{ID}/reprocess", headers=HEADER)
    assert answer.status_code == 202 and answer.json()["state"] == "queued"
    assert review.calls == [("reprocess", ID)]


def test_a_service_started_without_a_media_folder_still_starts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The store is opened on first use: an unwritable default folder must not stop `create_app`."""
    monkeypatch.setenv("VIDEO_LTI_GATEWAY_URL", "https://gw.invalid")
    monkeypatch.setenv("VIDEO_DATABASE_URL", "postgresql://x@127.0.0.1:1/x")
    monkeypatch.setenv("GATEWAY_BASE_URL", BASE)
    monkeypatch.setenv("MEDIA_ROOT", "/proc/definitely/not/writable")
    assert (
        TestClient(create_app(Settings.from_env({}))).get("/health").status_code == 200
    )

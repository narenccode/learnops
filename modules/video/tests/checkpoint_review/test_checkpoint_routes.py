"""FR-V-14 (part): the checkpoint routes (design 15.5), with a fake gateway and a fake service."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from lti.gateway.csrf import csrf_token

from video.checkpoints.routes import Checkpoints
from video.config import Settings
from video.review.routes import Refusal
from video.web import create_app

BASE = "https://gateway.invalid"
ID = "11111111-1111-1111-1111-111111111111"
HEADER = {"X-LearnOps-CSRF": csrf_token("abc"), "Origin": BASE}
MENTOR = Principal("https://moodle.invalid", "7", "mentor", "42", None)
ADMIN = Principal("https://moodle.invalid", "1", "administrator", "42", None)
LEARNER = Principal("https://moodle.invalid", "9", "learner", "42", None)
QUESTION = {
    "question": "What?",
    "correct_answer": "This",
    "distractors": ["That", "Other"],
    "explanation": "",
}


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


class Service:
    def __init__(self, refuse: Refusal | None = None) -> None:
        self.refuse = refuse
        self.calls: list[tuple[Any, ...]] = []

    def _do(self, *call: Any) -> dict[str, Any]:
        self.calls.append(call)
        if self.refuse:
            raise self.refuse
        return {"ok": True}

    def cards(self, who: Principal, lesson_id: str) -> dict[str, Any]:
        self._do("cards", who.context_id, lesson_id)
        return {"checkpoints": [], "download": False}

    def edit(
        self,
        who: Principal,
        lesson_id: str,
        chapter: int,
        questions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return self._do("edit", lesson_id, chapter, questions)

    def approve(
        self, who: Principal, lesson_id: str, chapter: int | None
    ) -> dict[str, Any]:
        return self._do("approve", lesson_id, chapter)

    def download(self, who: Principal, lesson_id: str) -> bytes:
        self._do("download", who.context_id, lesson_id)
        return b"PK-the-zip"

    def draft(
        self, who: Principal, lesson_id: str, chapter: int | None
    ) -> dict[str, Any]:
        return self._do("draft", lesson_id, chapter)


def client(
    service: Service, who: Principal = MENTOR, cookie: bool = True
) -> TestClient:
    checkpoints: Checkpoints = service
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(who), Lessons(), BASE),
        checkpoints=checkpoints,
    )
    made = TestClient(app, base_url="https://testserver")
    if cookie:
        made.cookies.set(SESSION_COOKIE, "abc")
    return made


CHANGES = [
    ("patch", f"/lessons/{ID}/checkpoints/2", {"questions": [QUESTION]}),
    ("post", f"/lessons/{ID}/checkpoints/approve", {"chapter": 2}),
    ("post", f"/lessons/{ID}/checkpoints/approve", None),
    ("post", f"/lessons/{ID}/checkpoints/draft", {"chapter": 2}),
    ("post", f"/lessons/{ID}/checkpoints/draft", None),
]
ALL = [*CHANGES, ("get", f"/lessons/{ID}/checkpoints", None)]


@pytest.mark.parametrize(("method", "path", "body"), CHANGES)
def test_a_change_without_the_csrf_header_is_refused_and_nothing_runs(
    method: str, path: str, body: Any
) -> None:
    service = Service()
    answer = client(service, ADMIN).request(method, path, json=body)
    assert answer.status_code == 403 and answer.json()["error"] == "not_from_the_page"
    assert service.calls == []


@pytest.mark.parametrize(("method", "path", "body"), ALL)
def test_no_session_is_a_401(method: str, path: str, body: Any) -> None:
    answer = client(Service(), cookie=False).request(
        method, path, json=body, headers=HEADER
    )
    assert answer.status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), ALL)
def test_a_learner_is_refused_and_nothing_runs(
    method: str, path: str, body: Any
) -> None:
    service = Service()
    answer = client(service, LEARNER).request(method, path, json=body, headers=HEADER)
    assert answer.status_code == 403 and service.calls == []


@pytest.mark.parametrize(("method", "path", "body"), ALL)
def test_a_lesson_id_that_is_not_a_uuid_is_404_and_nothing_runs(
    method: str, path: str, body: Any
) -> None:
    service = Service()
    answer = client(service).request(
        method, path.replace(ID, "not-a-lesson"), json=body, headers=HEADER
    )
    assert answer.status_code == 404 and service.calls == []


@pytest.mark.parametrize("who", [MENTOR, ADMIN])
def test_a_mentor_and_an_administrator_can_read_the_cards(who: Principal) -> None:
    service = Service()
    answer = client(service, who).get(f"/lessons/{ID}/checkpoints")
    assert answer.status_code == 200 and answer.json()["checkpoints"] == []
    assert service.calls == [("cards", "42", ID)]
    assert answer.headers["cache-control"] == "no-store"


def test_an_edit_passes_the_chapter_and_the_questions() -> None:
    service = Service()
    answer = client(service).patch(
        f"/lessons/{ID}/checkpoints/3", json={"questions": [QUESTION]}, headers=HEADER
    )
    assert answer.status_code == 200
    assert service.calls == [("edit", ID, 3, [QUESTION])]


@pytest.mark.parametrize("chapter", ["0", "100", "x", "-1", "1.5"])
def test_a_chapter_outside_1_to_99_is_refused_before_the_service(chapter: str) -> None:
    service = Service()
    answer = client(service).patch(
        f"/lessons/{ID}/checkpoints/{chapter}",
        json={"questions": [QUESTION]},
        headers=HEADER,
    )
    assert answer.status_code in (404, 422) and service.calls == []


@pytest.mark.parametrize("body", [None, [], {}, {"questions": "x"}, {"questions": [1]}])
def test_an_edit_body_that_is_not_a_list_of_questions_is_422(body: Any) -> None:
    service = Service()
    answer = client(service).patch(
        f"/lessons/{ID}/checkpoints/1", json=body, headers=HEADER
    )
    assert answer.status_code == 422 and service.calls == []


def test_approving_one_chapter_and_approving_all() -> None:
    service = Service()
    web = client(service)
    assert (
        web.post(
            f"/lessons/{ID}/checkpoints/approve", json={"chapter": 2}, headers=HEADER
        ).status_code
        == 200
    )
    assert (
        web.post(f"/lessons/{ID}/checkpoints/approve", headers=HEADER).status_code
        == 200
    )
    assert service.calls == [("approve", ID, 2), ("approve", ID, None)]


@pytest.mark.parametrize(
    "body", [{"chapter": 0}, {"chapter": 100}, {"chapter": "x"}, {"chapter": True}, [1]]
)
def test_a_bad_approve_body_is_422(body: Any) -> None:
    service = Service()
    answer = client(service).post(
        f"/lessons/{ID}/checkpoints/approve", json=body, headers=HEADER
    )
    assert answer.status_code == 422 and service.calls == []


def test_a_refusal_from_the_service_is_shown_with_its_status_and_message() -> None:
    service = Service(
        Refusal(409, "not_possible", "Chapter 2 is stale. Draft it again.")
    )
    answer = client(service).post(
        f"/lessons/{ID}/checkpoints/approve", json={"chapter": 2}, headers=HEADER
    )
    assert answer.status_code == 409
    assert answer.json() == {
        "error": "not_possible",
        "message": "Chapter 2 is stale. Draft it again.",
    }


def test_the_routes_are_not_there_when_the_feature_is_off() -> None:
    app = create_app(Settings.from_env({}), status=(Sessions(), Lessons(), BASE))
    web = TestClient(app, base_url="https://testserver")
    web.cookies.set(SESSION_COOKIE, "abc")
    assert web.get(f"/lessons/{ID}/checkpoints").status_code == 404


DOWNLOAD = f"/lessons/{ID}/checkpoints/download"


def test_a_mentor_and_an_administrator_can_download_the_zip() -> None:
    for who in (MENTOR, ADMIN):
        service = Service()
        answer = client(service, who).get(DOWNLOAD)
        assert answer.status_code == 200 and answer.content == b"PK-the-zip"
        assert answer.headers["content-type"] == "application/zip"
        assert (
            answer.headers["content-disposition"]
            == 'attachment; filename="checkpoints.zip"'
        )
        assert answer.headers["cache-control"] == "no-store"
        assert answer.headers["x-content-type-options"] == "nosniff"
        assert service.calls == [("download", "42", ID)]


def test_the_download_is_a_get_and_needs_no_csrf_header() -> None:
    assert client(Service()).get(DOWNLOAD).status_code == 200
    assert client(Service()).post(DOWNLOAD, headers=HEADER).status_code == 405


def test_a_learner_cannot_download_and_nothing_runs() -> None:
    service = Service()
    answer = client(service, LEARNER).get(DOWNLOAD)
    assert answer.status_code == 403 and service.calls == []


def test_no_session_cannot_download() -> None:
    service = Service()
    assert client(service, cookie=False).get(DOWNLOAD).status_code == 401
    assert service.calls == []


def test_a_lesson_id_that_is_not_a_uuid_is_not_found_before_the_service() -> None:
    service = Service()
    answer = client(service).get("/lessons/not-a-uuid/checkpoints/download")
    assert answer.status_code == 404 and service.calls == []


def test_a_refusal_when_nothing_is_approved_keeps_its_status_and_message() -> None:
    service = Service(Refusal(409, "nothing_approved", "Approve a chapter first."))
    answer = client(service).get(DOWNLOAD)
    assert answer.status_code == 409
    assert answer.json()["error"] == "nothing_approved"
    assert "Approve a chapter first." in answer.json()["message"]
    assert answer.headers["cache-control"] == "no-store"


def test_a_draft_request_passes_the_chapter_or_none_and_the_answer_is_not_cached() -> (
    None
):
    service = Service()
    web = client(service)
    one = web.post(
        f"/lessons/{ID}/checkpoints/draft", json={"chapter": 2}, headers=HEADER
    )
    every = web.post(f"/lessons/{ID}/checkpoints/draft", headers=HEADER)
    assert one.status_code == 200 and every.status_code == 200
    assert service.calls == [("draft", ID, 2), ("draft", ID, None)]
    assert one.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "body", [[], {"chapter": 0}, {"chapter": True}, {"chapter": "2"}, {"other": 1}]
)
def test_a_bad_draft_body_is_422_and_nothing_runs(body: Any) -> None:
    service = Service()
    answer = client(service).post(
        f"/lessons/{ID}/checkpoints/draft", json=body, headers=HEADER
    )
    assert answer.status_code == 422 and service.calls == []


def test_a_refused_draft_keeps_its_status_and_words() -> None:
    service = Service(Refusal(409, "not_ready", "Approve the lesson first."))
    answer = client(service).post(f"/lessons/{ID}/checkpoints/draft", headers=HEADER)
    assert answer.status_code == 409 and answer.json()["error"] == "not_ready"
    assert answer.json()["message"] == "Approve the lesson first."

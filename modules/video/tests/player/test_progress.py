"""FR-X-13 (part): watched time ranges, its routes and the removal command. Made-up ids only."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, Principal
from lti.gateway.csrf import CSRF_HEADER, csrf_token
from video.config import Settings
from video.player.progress import Progress, ProgressParts, TooManyRanges, merge
from video.web import create_app

BASE = "https://gateway.invalid"
LESSON = "11111111-1111-1111-1111-111111111111"
COOKIE = "made-up-cookie"


def test_ranges_are_joined_and_put_in_order() -> None:
    assert merge([(10, 20), (0, 5)], [(5, 8), (18, 30), (40, 40)]) == [
        (0, 8),
        (10, 30),
    ]


class Sessions:
    def __init__(self, role: str) -> None:
        self.who = Principal("https://moodle.invalid", "7", role, "42", None)

    def session(self, cookie: str) -> Principal:
        return self.who


class Store:
    def __init__(self) -> None:
        self.saved: list[tuple[str, Progress]] = []

    def read(self, who: Principal, lesson_id: str) -> Progress | None:
        if lesson_id != LESSON:
            return None
        return self.saved[-1][1] if self.saved else Progress()

    def save(self, who: Principal, lesson_id: str, sent: Progress) -> Progress | None:
        if lesson_id != LESSON:
            return None
        self.saved.append((who.sub, sent))
        return sent


def client(store: Store, role: str = "mentor") -> TestClient:
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(role), object(), BASE),  # type: ignore[arg-type]
        progress=ProgressParts(store),
    )
    made = TestClient(app, base_url="https://testserver")
    made.cookies.set(SESSION_COOKIE, COOKIE)
    return made


def put(api: TestClient, body: Any, lesson: str = LESSON, csrf: bool = True) -> Any:
    headers = {"Origin": BASE, CSRF_HEADER: csrf_token(COOKIE)} if csrf else {}
    return api.put(f"/lessons/{lesson}/progress", json=body, headers=headers)


BODY = {"segments": [[0, 15.5]], "position_s": 15.5, "mode": "pip"}


def test_a_person_saves_and_reads_their_own_progress() -> None:
    store = Store()
    api = client(store)
    assert put(api, BODY).status_code == 200
    answer = api.get(f"/lessons/{LESSON}/progress")
    assert answer.json() == BODY and answer.headers["cache-control"] == "no-store"
    assert [sub for sub, _ in store.saved] == ["7"]


def test_a_learner_and_a_foreign_page_are_refused() -> None:
    store = Store()
    assert put(client(store, "learner"), BODY).status_code == 403
    assert put(client(store), BODY, csrf=False).status_code == 403
    assert store.saved == []


@pytest.mark.parametrize("lesson", ["nope", "22222222-2222-2222-2222-222222222222"])
def test_an_unknown_lesson_is_not_found(lesson: str) -> None:
    assert put(client(Store()), BODY, lesson).status_code == 404
    assert client(Store()).get(f"/lessons/{lesson}/progress").status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"segments": [[5, 1]]},
        {"segments": [[-1, 1]]},
        {"segments": [[0, 1e9]]},
        {"segments": [[0]]},
        {"segments": [[0, 1]] * 2001},
        {"position_s": -1},
        {"mode": "sideways"},
        {"extra": 1},
    ],
)
def test_a_bad_body_is_refused(changes: dict[str, Any]) -> None:
    store = Store()
    assert put(client(store), {**BODY, **changes}).status_code == 422
    assert store.saved == []


class Full(Store):
    def save(self, who: Principal, lesson_id: str, sent: Progress) -> Progress | None:
        raise TooManyRanges


def test_too_many_ranges_are_refused_not_dropped() -> None:
    answer = put(client(Full()), BODY)
    assert (answer.status_code, answer.json()["error"]) == (409, "too_many_ranges")


class Answers(Store):
    def __init__(self, found: bool | None = True) -> None:
        super().__init__()
        self.found = found
        self.answers: list[tuple[str, str, list[str]]] = []

    def answer(
        self, who: Principal, lesson_id: str, ref: str, chosen: list[str]
    ) -> bool | None:
        if self.found:
            self.answers.append((who.sub, ref, chosen))
        return self.found


def post(
    api: TestClient, body: Any, *, csrf: bool = True, ref: str = "check-01"
) -> Any:
    headers = {"Origin": BASE, CSRF_HEADER: csrf_token(COOKIE)} if csrf else {}
    return api.post(f"/lessons/{LESSON}/activities/{ref}", json=body, headers=headers)


def test_a_persons_quiz_answer_is_recorded() -> None:
    store = Answers()
    assert post(client(store), {"answers": ["A loop"]}).status_code == 200
    assert store.answers == [("7", "check-01", ["A loop"])]


@pytest.mark.parametrize(
    ("found", "body", "status"),
    [
        (None, {"answers": ["A loop"]}, 404),  # no approved quiz here
        (False, {"answers": ["Something else"]}, 422),
        (True, {"answers": []}, 422),
        (True, {"answers": [1]}, 422),
        (True, {"answers": ["A loop"], "score": 1}, 422),
    ],
)
def test_an_answer_that_does_not_fit_is_refused(
    found: bool | None, body: Any, status: int
) -> None:
    store = Answers(found)
    assert post(client(store), body).status_code == status
    assert store.answers == []


def test_recording_needs_our_page_and_a_mentor() -> None:
    store = Answers()
    assert post(client(store), {"answers": ["x"]}, csrf=False).status_code == 403
    assert post(client(store, "learner"), {"answers": ["x"]}).status_code == 403
    assert post(client(store), {"answers": ["x"]}, ref="Bad_Ref").status_code == 404
    assert store.answers == []


class Finished(Store):
    def answered(self, who: Principal, lesson_id: str) -> list[str] | None:
        return ["check-01"] if lesson_id == LESSON else None


def test_a_person_reads_which_quizzes_they_finished() -> None:
    answer = client(Finished()).get(f"/lessons/{LESSON}/answers")
    assert answer.json() == {"answered": ["check-01"]}
    assert answer.headers["cache-control"] == "no-store"
    assert (
        client(Finished(), "learner").get(f"/lessons/{LESSON}/answers").status_code
        == 403
    )
    other = LESSON.replace("1", "2")
    assert client(Finished()).get(f"/lessons/{other}/answers").status_code == 404


def test_a_save_may_carry_an_order_and_it_is_answered_back_without_the_writer() -> None:
    store = Store()
    sent = post_put({**BODY, "order": 1_700_000_000_000_001, "writer": "a1-b2"}, store)
    assert sent.status_code == 200
    assert sent.json()["order"] == 1_700_000_000_000_001
    assert "writer" not in sent.json()
    assert store.saved[0][1].order == 1_700_000_000_000_001


@pytest.mark.parametrize("order", [-1, 1.5, "1", 2**60, True])
def test_an_order_that_is_not_a_whole_number_in_range_is_refused(order: Any) -> None:
    store = Store()
    assert post_put({**BODY, "order": order}, store).status_code == 422
    assert store.saved == []


def post_put(body: Any, store: Store) -> Any:
    return put(client(store), body)


def test_the_stored_order_is_read_back_so_the_page_can_count_on_from_it() -> None:
    store = Store()
    store.saved.append(("7", Progress(position_s=3, order=42)))
    answer = client(store).get(f"/lessons/{LESSON}/progress")
    assert answer.json()["order"] == 42

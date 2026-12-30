"""FR-X-01 (part): the lesson a Moodle placement opens. Fake gateway and repository, made-up ids."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, Principal
from lti.gateway.csrf import CSRF_HEADER, csrf_token
from video.config import Settings
from video.player.placement import PlacementParts
from video.web import create_app

BASE = "https://gateway.invalid"
LESSON = "11111111-1111-1111-1111-111111111111"
COOKIE = "made-up-cookie"


class Sessions:
    def __init__(self, role: str, link: str | None) -> None:
        self.who = Principal(
            "https://moodle.invalid", "7", role, "42", None, resource_link_id=link
        )

    def session(self, cookie: str) -> Principal:
        return self.who


class Placements:
    def __init__(self, lesson: str | None = None) -> None:
        self.lesson = lesson
        self.saved: list[str] = []

    def get(self, who: Principal) -> str | None:
        return self.lesson

    def set(self, who: Principal, lesson_id: str) -> bool:
        if lesson_id != LESSON:
            return False
        self.saved.append(lesson_id)
        self.lesson = lesson_id
        return True


def client(
    store: Placements, role: str = "mentor", link: str | None = "link-1"
) -> TestClient:
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(role, link), object(), BASE),  # type: ignore[arg-type]
        placement=PlacementParts(store),
    )
    made = TestClient(app, base_url="https://testserver")
    made.cookies.set(SESSION_COOKIE, COOKIE)
    return made


def put(api: TestClient, body: Any, *, csrf: bool = True) -> Any:
    headers = {"Origin": BASE, CSRF_HEADER: csrf_token(COOKIE)} if csrf else {}
    return api.put("/placement", json=body, headers=headers)


@pytest.mark.parametrize(
    ("role", "can_set"), [("mentor", True), ("administrator", False)]
)
def test_the_chosen_lesson_is_read_uncached(role: str, can_set: bool) -> None:
    answer = client(Placements(LESSON), role).get("/placement")
    assert answer.json() == {"lesson": LESSON, "can_set": can_set}
    assert answer.headers["cache-control"] == "no-store"


def test_a_mentor_chooses_a_lesson() -> None:
    store = Placements()
    answer = put(client(store), {"lesson": LESSON})
    assert answer.status_code == 200 and store.saved == [LESSON]


def test_only_a_mentor_may_choose() -> None:
    store = Placements()
    assert (
        put(client(store, "administrator"), {"lesson": LESSON}).status_code == 403
    )
    assert client(store, "learner").get("/placement").status_code == 403
    assert store.saved == []


def test_a_change_must_come_from_our_page() -> None:
    store = Placements()
    assert put(client(store), {"lesson": LESSON}, csrf=False).status_code == 403
    assert store.saved == []


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"lesson": "22222222-2222-2222-2222-222222222222"}, 404),  # not this course
        ({"lesson": "nope"}, 422),
        ({}, 422),
        ([LESSON], 422),
    ],
)
def test_a_bad_choice_is_refused(body: Any, status: int) -> None:
    store = Placements()
    assert put(client(store), body).status_code == status
    assert store.saved == []


def test_a_launch_without_a_placement_says_so() -> None:
    answer = client(Placements(), link=None).get("/placement")
    assert (answer.status_code, answer.json()["error"]) == (409, "no_placement")

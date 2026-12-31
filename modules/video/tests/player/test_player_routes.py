"""FR-X-02: who may read a lesson for the player, and when. Fake gateway and repository."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from media_paths.signing import MediaSigningConfigError, NoneSigner
from video.config import Settings
from video.player.repository import PlayerRow
from video.player.routes import PlayerParts
from video.web import create_app

FOLDER = "courses/intro/01-basics/01-welcome"
LESSON_ID = "11111111-1111-1111-1111-111111111111"
BASE = "https://gateway.invalid"
Make = Callable[..., Any]


def person(role: str = "mentor") -> Principal:
    return Principal("https://moodle.invalid", "7", role, "42", None)


class Sessions:
    def __init__(
        self, role: str = "mentor", refuse: AccessRefused | None = None
    ) -> None:
        self.role, self.refuse = role, refuse

    def session(self, cookie: str) -> Principal:
        if self.refuse:
            raise self.refuse
        return person(self.role)


class Repository:
    def __init__(self, state: str = "ready", review: str = "approved") -> None:
        self.row = PlayerRow(folder=FOLDER, state=state, review_state=review)
        self.asked: list[str] = []

    def find(self, who: Principal, lesson_id: str) -> PlayerRow | None:
        self.asked.append(lesson_id)
        return self.row if lesson_id == LESSON_ID else None


def signer() -> NoneSigner:
    return NoneSigner("https://media.invalid")


def client(
    store: Any,
    repository: Repository | None = None,
    sessions: Sessions | None = None,
    make_signer: Callable[[], Any] = signer,
    cookie: bool = True,
) -> TestClient:
    app = create_app(
        Settings.from_env({}),
        status=(sessions or Sessions(), object(), BASE),  # type: ignore[arg-type]
        player=PlayerParts(repository or Repository(), lambda: store, make_signer),
    )
    made = TestClient(app, base_url="https://testserver")
    if cookie:
        made.cookies.set(SESSION_COOKIE, "made-up-cookie")
    return made


def get(api: TestClient, lesson_id: str = LESSON_ID) -> Any:
    return api.get(f"/lessons/{lesson_id}/player")


@pytest.mark.parametrize("role", ["mentor", "administrator"])
def test_a_mentor_or_administrator_gets_the_lesson_uncached(
    make_lesson: Make, role: str
) -> None:
    answer = get(client(make_lesson(), sessions=Sessions(role)))
    assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
    body = answer.json()
    assert (body["mode"], body["approved"]) == ("single", True)
    assert body["tracks"][0]["url"] == f"https://media.invalid/{FOLDER}/720p.mp4"


def test_an_unapproved_lesson_says_it_is_a_draft(make_lesson: Make) -> None:
    answer = get(client(make_lesson(), Repository(review="draft")))
    assert answer.json()["approved"] is False


def test_another_courses_lesson_and_a_bad_id_are_not_found(make_lesson: Make) -> None:
    repository = Repository()
    api = client(make_lesson(), repository)
    for other in ("22222222-2222-2222-2222-222222222222", "not-an-id"):
        assert get(api, other).status_code == 404
    assert "not-an-id" not in repository.asked


def test_a_learner_is_refused_and_nothing_is_read(make_lesson: Make) -> None:
    repository = Repository()
    answer = get(client(make_lesson(), repository, Sessions("learner")))
    assert answer.status_code == 403 and repository.asked == []


def test_without_a_session_nothing_is_read(make_lesson: Make) -> None:
    repository = Repository()
    assert get(client(make_lesson(), repository, cookie=False)).status_code == 401
    ended = Sessions(refuse=AccessRefused(401, "session_ended", "Open it from Moodle."))
    assert get(client(make_lesson(), repository, ended)).status_code == 401
    assert repository.asked == []


def test_a_lesson_still_processing_says_so(make_lesson: Make) -> None:
    answer = get(client(make_lesson(), Repository(state="processing")))
    assert (answer.status_code, answer.json()["error"]) == (409, "not_ready")


def test_an_unusable_manifest_gets_a_plain_message(make_lesson: Make) -> None:
    answer = get(client(make_lesson(files={"lesson.json": "secret text"})))
    assert (answer.status_code, answer.json()["error"]) == (409, "unplayable")
    assert "mentor" in answer.json()["message"] and "secret" not in answer.text


def test_no_media_address_set_up_gets_a_plain_message(make_lesson: Make) -> None:
    def broken() -> NoneSigner:
        raise MediaSigningConfigError("MEDIA_BASE_URL is not set.")

    answer = get(client(make_lesson(), make_signer=broken))
    assert (answer.status_code, answer.json()["error"]) == (503, "media_unavailable")


@pytest.mark.parametrize("flag", ["", "false", "1"])
def test_with_the_feature_off_the_route_does_not_exist(
    monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv("FEATURE_PLAYER", flag)
    app = create_app(
        Settings.from_env({}),
        status=(Sessions(), object(), BASE),  # type: ignore[arg-type]
    )
    assert "/lessons/{lesson_id}/player" not in [
        getattr(route, "path", "") for route in app.routes
    ]


def transcript(api: TestClient, lesson_id: str = LESSON_ID) -> Any:
    return api.get(f"/lessons/{lesson_id}/player/transcript")


# The contract's own example, so that the test follows B5.4.
EXAMPLE = Path(__file__).resolve().parents[4] / "contracts/examples"
SEGMENTS = json.loads(
    (EXAMPLE / "model-interface.v1.transcript.json").read_text(encoding="utf-8")
)


def test_the_transcript_is_served_without_word_times(make_lesson: Make) -> None:
    store = make_lesson(files={"transcript.en.json": json.dumps(SEGMENTS)})
    answer = transcript(client(store))
    assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
    wanted = [
        {key: s[key] for key in ("start", "end", "text")} for s in SEGMENTS["segments"]
    ]
    assert wanted and answer.json() == {"segments": wanted}


@pytest.mark.parametrize("content", [None, "not json", '{"segments": "no"}'])
def test_a_missing_or_bad_transcript_is_not_found(
    make_lesson: Make, content: str | None
) -> None:
    store = make_lesson(files={"transcript.en.json": content})
    answer = transcript(client(store))
    assert (answer.status_code, answer.json()["error"]) == (404, "no_transcript")


def test_the_transcript_is_refused_like_the_lesson(make_lesson: Make) -> None:
    store = make_lesson(files={"transcript.en.json": json.dumps(SEGMENTS)})
    assert transcript(client(store, cookie=False)).status_code == 401
    learner = client(store, sessions=Sessions("learner"))
    assert transcript(learner).status_code == 403
    assert transcript(client(store), "nope").status_code == 404

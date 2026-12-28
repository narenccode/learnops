"""FR-V-09 (part): the status page shows when BigBlueButton was last polled. Fake gateway and store."""

from datetime import datetime, timezone
from typing import Any

from fastapi.testclient import TestClient

from gateway_session import SESSION_COOKIE, AccessRefused
from video.config import Settings
from video.web import create_app

from tests.status.test_status_routes import BASE, COOKIE, Sessions

POLLED = datetime(2026, 12, 19, 10, 30, tzinfo=timezone.utc)


class Store:
    """Only what `GET /bbb-poll` needs; it counts reads so a refused request can be shown to read nothing."""

    def __init__(self, polled: datetime | None) -> None:
        self.polled = polled
        self.reads = 0

    def bbb_last_poll(self) -> datetime | None:
        self.reads += 1
        return self.polled

    def list(self, who: Any) -> list[dict[str, Any]]:
        return []


def client(
    store: Store, sessions: Sessions | None = None, cookie: bool = True
) -> TestClient:
    app = create_app(
        Settings.from_env({}), status=(sessions or Sessions(), store, BASE)
    )
    made = TestClient(app, base_url="https://testserver")
    if cookie:
        made.cookies.set(SESSION_COOKIE, COOKIE)
    return made


def test_the_last_poll_is_given_in_utc_and_is_not_cached() -> None:
    answer = client(Store(POLLED)).get("/bbb-poll")
    assert answer.status_code == 200
    assert answer.json() == {"last_poll": "2026-12-19T10:30:00+00:00"}
    assert answer.headers["Cache-Control"] == "no-store"


def test_no_poll_yet_is_null_not_an_error() -> None:
    answer = client(Store(None)).get("/bbb-poll")
    assert answer.status_code == 200 and answer.json() == {"last_poll": None}


def test_without_a_cookie_nothing_is_read() -> None:
    store = Store(POLLED)
    answer = client(store, cookie=False).get("/bbb-poll")
    assert answer.status_code == 401 and store.reads == 0


def test_a_refused_session_reads_nothing() -> None:
    store = Store(POLLED)
    refused = Sessions(
        AccessRefused(403, "not_allowed", "Only mentors and administrators.")
    )
    answer = client(store, refused).get("/bbb-poll")
    assert answer.status_code == 403 and store.reads == 0

"""The shared.course_link writer (B3 ADR §13; decision 0015 item 5). Test data only.

The Moodle lookup and the database are fakes here: these tests check when the gateway writes the
row and that nothing it does can stop a launch. The SQL runs in test_course_link_db.py.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from lti.gateway.app import SESSION_COOKIE, create_app
from lti.gateway.config import GatewayConfigError, config_from_env
from lti.gateway.course_link import (
    DATABASE_VARIABLE,
    FLAG_VARIABLE,
    MOODLE_TIMEOUT_SECONDS,
    SITE_VARIABLE,
    WAIT_SECONDS,
    CourseLink,
    CourseLinkWriter,
    writer_from_env,
)
from lti.gateway.sessions import InMemorySessionStore
from lti.gateway.tests.test_gateway import (
    ENV,
    EXAMPLES,
    Clock,
    FakeVerifier,
    launch,
)
from lti.gateway.verifier import LaunchRefused, LaunchResult
from moodle_ws import Course
from moodle_ws.errors import MoodleUnreachable

ISS = "https://moodle53.test"


def result(example: str = "instructor-mentor.json", **changes: Any) -> LaunchResult:
    """A verified launch from the contract examples. `changes` skip validation on purpose, so a
    test can hold a value the verifier would never produce."""
    loaded = LaunchResult.model_validate(
        json.loads((EXAMPLES / example).read_text(encoding="utf-8"))
    )
    return loaded.model_copy(update=changes) if changes else loaded


def in_context(launched: LaunchResult, context_id: str) -> LaunchResult:
    context = launched.context.model_copy(update={"id": context_id})
    return launched.model_copy(update={"context": context})


class FakeStore:
    def __init__(
        self,
        existing: bool = False,
        outcome: str = "inserted",
        fail_on: str | None = None,
    ) -> None:
        self.existing = existing
        self.outcome = outcome
        self.fail_on = fail_on
        self.exists_calls: list[tuple[str, str]] = []
        self.inserted: list[CourseLink] = []

    def exists(self, iss: str, lti_context_id: str) -> bool:
        self.exists_calls.append((iss, lti_context_id))
        if self.fail_on == "exists":
            raise RuntimeError("database is down")
        return self.existing

    def insert(self, link: CourseLink) -> str:
        if self.fail_on == "insert":
            raise RuntimeError("database is down")
        self.inserted.append(link)
        return self.outcome


class FakeLookup:
    def __init__(self, course: Course | None, error: Exception | None = None) -> None:
        self.course = course
        self.error = error
        self.asked: list[int] = []

    def __call__(self, course_id: int) -> Course | None:
        self.asked.append(course_id)
        if self.error is not None:
            raise self.error
        return self.course


def course(shortname: str = "LABSTUDIO", course_id: int = 70) -> Course:
    return Course(id=course_id, shortname=shortname, fullname="A made-up course")


def writer(
    store: FakeStore, lookup: FakeLookup | None = None
) -> tuple[CourseLinkWriter, FakeLookup]:
    lookup = lookup or FakeLookup(course())
    return CourseLinkWriter("moodle53", lookup, store), lookup


def test_a_mentor_launch_writes_the_link() -> None:
    store = FakeStore()
    link_writer, lookup = writer(store, FakeLookup(course(course_id=38)))
    launched = in_context(result(), "38")
    assert launched.role == "mentor"
    assert link_writer.record(launched) == "written"
    assert lookup.asked == [38]
    assert store.inserted == [CourseLink(launched.iss, "moodle53", 38, "LABSTUDIO")]


def test_an_administrator_launch_writes_the_link() -> None:
    store = FakeStore()
    link_writer, _ = writer(store)
    launched = result("institution-administrator.json")
    assert launched.role == "administrator"
    assert link_writer.record(launched) == "written"
    assert len(store.inserted) == 1


def test_a_learner_never_writes() -> None:
    store = FakeStore()
    link_writer, lookup = writer(store)
    assert link_writer.record(result(role="learner")) == "skipped_role"
    assert store.exists_calls == [] and store.inserted == [] and lookup.asked == []


@pytest.mark.parametrize("context_id", ["0", "007", "abc", "", "-3", "1.5"])
def test_a_context_that_is_not_a_course_id_is_skipped(context_id: str) -> None:
    store = FakeStore()
    link_writer, lookup = writer(store)
    assert link_writer.record(in_context(result(), context_id)) == "skipped_context"
    assert lookup.asked == [] and store.inserted == []


def test_an_existing_link_is_kept_and_moodle_is_not_asked() -> None:
    store = FakeStore(existing=True)
    link_writer, lookup = writer(store)
    launched = result()
    assert link_writer.record(launched) == "exists"
    assert store.exists_calls == [(launched.iss, launched.context.id)]
    assert lookup.asked == [] and store.inserted == []


def test_a_course_moodle_does_not_show_writes_nothing() -> None:
    store = FakeStore()
    link_writer, _ = writer(store, FakeLookup(None))
    assert link_writer.record(result()) == "course_not_found"
    assert store.inserted == []


def test_a_failed_lookup_writes_nothing_and_does_not_raise() -> None:
    store = FakeStore()
    error = MoodleUnreachable("Moodle did not answer.")
    link_writer, _ = writer(store, FakeLookup(None, error))
    assert link_writer.record(result()) == "lookup_failed"
    assert store.inserted == []


@pytest.mark.parametrize("failing", ["exists", "insert"])
def test_a_database_failure_does_not_raise(failing: str) -> None:
    link_writer, _ = writer(FakeStore(fail_on=failing))
    assert link_writer.record(result()) == "store_failed"


def test_a_link_to_another_issuer_for_the_same_course_is_reported_not_changed() -> None:
    link_writer, _ = writer(FakeStore(outcome="conflict"))
    assert link_writer.record(result()) == "conflict"


def test_a_row_that_appeared_meanwhile_counts_as_existing() -> None:
    link_writer, _ = writer(FakeStore(outcome="exists"))
    assert link_writer.record(result()) == "exists"


@pytest.mark.parametrize(
    ("moodle_says", "stored"),
    [("T&amp;1", "T&1"), ("LABSTUDIO", "LABSTUDIO"), ("  ", None)],
)
def test_the_short_name_is_stored_as_text(moodle_says: str, stored: str | None) -> None:
    store = FakeStore()
    link_writer, _ = writer(store, FakeLookup(course(shortname=moodle_says)))
    link_writer.record(result())
    assert store.inserted[0].course_shortname == stored


# The gateway: a launch is never stopped by the writer.


class RecordingWriter:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.seen: list[LaunchResult] = []

    def record(self, launched: LaunchResult) -> str:
        self.seen.append(launched)
        if self.error is not None:
            raise self.error
        return "written"


def gateway_client(verifier: FakeVerifier, links: RecordingWriter | None) -> TestClient:
    clock = Clock()
    app = create_app(
        config_from_env(ENV),
        verifier=verifier,
        store=InMemorySessionStore(clock),
        clock=clock,
        course_links=links,
    )
    return TestClient(app, base_url="https://gateway.test", follow_redirects=False)


def test_a_verified_launch_is_recorded_once() -> None:
    links = RecordingWriter()
    client = gateway_client(FakeVerifier(), links)
    assert launch(client, "video").status_code == 303
    assert len(links.seen) == 1
    assert links.seen[0].iss == FakeVerifier().result["iss"]


def test_a_refused_launch_is_not_recorded() -> None:
    links = RecordingWriter()
    refusal = LaunchRefused("role", "role_not_allowed")
    client = gateway_client(FakeVerifier(refusal=refusal), links)
    assert launch(client, "video").status_code in (401, 403)
    assert links.seen == []


class SlowWriter:
    def record(self, launched: LaunchResult) -> str:
        time.sleep(1.0)
        return "written"


def test_a_slow_writer_holds_the_launch_only_for_the_wait_limit() -> None:
    clock = Clock()
    app = create_app(
        config_from_env(ENV),
        verifier=FakeVerifier(),
        store=InMemorySessionStore(clock),
        clock=clock,
        course_links=SlowWriter(),
        course_link_wait=0.1,
    )
    client = TestClient(app, base_url="https://gateway.test", follow_redirects=False)
    started = time.monotonic()
    response = launch(client, "video")
    assert response.status_code == 303
    assert time.monotonic() - started < 0.8


def test_a_writer_that_raises_does_not_stop_the_launch() -> None:
    links = RecordingWriter(RuntimeError("boom"))
    client = gateway_client(FakeVerifier(), links)
    response = launch(client, "video")
    assert response.status_code == 303 and client.cookies.get(SESSION_COOKIE)
    assert client.get("/lti/session").status_code == 200


# Settings: off unless asked for, and a half-set writer stops the gateway at start.

ON = {
    FLAG_VARIABLE: "true",
    SITE_VARIABLE: "moodle53",
    DATABASE_VARIABLE: "postgresql://gateway@db.test:5432/learnops",
    "MOODLE53_URL": ISS,
    "MOODLE53_WS_TOKEN": "made-up-token-value",
}


@pytest.mark.parametrize("flag", [None, "", "false", "no"])
def test_the_writer_is_off_unless_the_flag_is_true(flag: str | None) -> None:
    env = {} if flag is None else {FLAG_VARIABLE: flag}
    assert writer_from_env(env) is None


def test_a_complete_setting_builds_a_writer() -> None:
    pytest.importorskip("psycopg")
    assert isinstance(writer_from_env(ON), CourseLinkWriter)


@pytest.mark.parametrize(
    "missing", [SITE_VARIABLE, DATABASE_VARIABLE, "MOODLE53_URL", "MOODLE53_WS_TOKEN"]
)
def test_a_missing_setting_stops_the_gateway_and_names_it(missing: str) -> None:
    env = {k: v for k, v in ON.items() if k != missing}
    with pytest.raises(GatewayConfigError, match=missing):
        writer_from_env(env)


def test_a_missing_psycopg_stops_the_gateway_at_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "psycopg", None)  # an import of it now fails
    with pytest.raises(GatewayConfigError, match="psycopg"):
        writer_from_env(ON)


def test_the_writer_limits_are_short() -> None:
    assert WAIT_SECONDS <= 5 and MOODLE_TIMEOUT_SECONDS < WAIT_SECONDS


def test_an_unknown_site_is_refused() -> None:
    with pytest.raises(GatewayConfigError, match=SITE_VARIABLE):
        writer_from_env({**ON, SITE_VARIABLE: "moodle99"})


def test_a_database_address_must_be_postgresql() -> None:
    with pytest.raises(GatewayConfigError, match=DATABASE_VARIABLE):
        writer_from_env({**ON, DATABASE_VARIABLE: "mysql://x"})


def test_no_error_repeats_the_token_or_the_database_address() -> None:
    for broken in ({**ON, SITE_VARIABLE: "moodle99"}, {**ON, DATABASE_VARIABLE: "x"}):
        with pytest.raises(GatewayConfigError) as caught:
            writer_from_env(broken)
        text = str(caught.value)
        assert "made-up-token-value" not in text and "db.test" not in text

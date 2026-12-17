"""FR-S-01, FR-S-05: one activity's Markdown text, and the preview of text that is not saved (design section 6).

The session, the course links and the package store are the small fakes of the other route tests, and the
stored zip is the B8.2 sample course or a small zip made here, so these tests need no database. Test data
only: made-up issuer, users and courses.
"""

from __future__ import annotations

import io
import secrets
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_studio_packages_create import (
    BASE_URL,
    CSRF,
    HEADERS,
    SETTINGS_ENV,
    SessionsWithToken,
)
from test_studio_packages_web import (
    PACKAGE_A,
    UNKNOWN,
    FakeLinks,
    as_user,
    log_stream,  # noqa: F401  (a fixture, used by name)
)
from test_studio_preview_web import (
    ZipPackages,
    course_yaml,
    page,
    record_reads,
    sample,  # noqa: F401  (a fixture, used by name)
    sample_zip,  # noqa: F401  (a fixture the sample one uses)
    zip_bytes,
)

from studio.config import Settings
from studio.web import create_app

GUIDE = f"/api/packages/{PACKAGE_A}/activities/wk-01-guide"
TASK = f"/api/packages/{PACKAGE_A}/activities/wk-01-task"
RENDER = "/api/render"


def mentor(client: TestClient) -> TestClient:
    return as_user(client, "mentor-a")


def small(entries: dict[str, bytes]) -> tuple[TestClient, ZipPackages]:
    """A client over a small zip, with the token and Origin checks switched on."""
    packages = ZipPackages(zip_bytes(entries))
    app = create_app(
        Settings.from_env(SETTINGS_ENV),
        sessions=SessionsWithToken(),
        course_links=FakeLinks(),
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False), packages


@pytest.fixture
def renderer(log_stream: io.StringIO) -> Iterator[TestClient]:  # noqa: F811
    client, _ = small({"course.yaml": course_yaml(page("p1", "a.md")), "a.md": b"x"})
    yield mentor(client)


# --- GET /api/packages/{id}/activities/{idnumber} ------------------------------------------------


def test_the_markdown_of_one_activity_is_returned_with_its_place_and_the_version(
    sample: tuple[TestClient, ZipPackages],  # noqa: F811
) -> None:
    client, _ = sample
    response = mentor(client).get(GUIDE)
    assert response.status_code == 200
    body = response.json()
    assert body["package_id"] == str(PACKAGE_A)
    assert body["idnumber"] == "wk-01-guide"
    assert body["type"] == "page"
    assert body["section"]["number"] == 4
    assert (
        body["version"] == 3
    )  # the version the fake store holds; a later save names it
    assert body["has_body"] is True
    assert "Publish it at a web address" in body["body"]  # the Markdown, not the HTML
    assert "<p>" not in body["body"]
    assert response.headers["Cache-Control"] == "no-store"


def test_an_assignment_carries_its_points(
    sample: tuple[TestClient, ZipPackages],  # noqa: F811
) -> None:
    client, _ = sample
    body = mentor(client).get(TASK).json()
    assert body["type"] == "assignment"
    assert body["points"] == 25


def test_only_course_yaml_and_that_activitys_file_are_read(
    sample: tuple[TestClient, ZipPackages],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = sample
    names = record_reads(monkeypatch)
    mentor(client).get(GUIDE)
    assert names == ["course.yaml", "weeks/01-guide.md"]


def test_an_activity_is_found_by_idnumber_never_by_position_or_a_near_name(
    sample: tuple[TestClient, ZipPackages],  # noqa: F811
) -> None:
    client, _ = sample
    for wrong in (
        "0",
        "1",
        "WK-01-GUIDE",
        "wk-01-guid",
        "x" * 500,
    ):
        response = mentor(client).get(f"/api/packages/{PACKAGE_A}/activities/{wrong}")
        assert response.status_code == 404, wrong
        assert response.json()["error"] == "activity_not_found"
        assert (
            "x" * 100 not in response.text
        )  # a long value is cut, never echoed back in full


def test_a_file_name_with_a_slash_never_reaches_the_zip(
    sample: tuple[TestClient, ZipPackages],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = sample
    names = record_reads(monkeypatch)
    response = mentor(client).get(
        f"/api/packages/{PACKAGE_A}/activities/weeks%2f01-guide.md"
    )
    assert response.status_code == 404
    assert "weeks/01-guide.md" not in names


def test_an_activity_without_a_body_file_has_an_empty_text(
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    yaml = course_yaml("      - type: page\n        idnumber: p1\n        title: Empty")
    client, _ = small({"course.yaml": yaml})
    body = mentor(client).get(f"/api/packages/{PACKAGE_A}/activities/p1").json()
    assert body["body"] == "" and body["has_body"] is False


def test_two_activities_with_one_idnumber_are_not_guessed_between(
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    yaml = course_yaml(page("same", "a.md"), page("same", "b.md"))
    client, _ = small({"course.yaml": yaml, "a.md": b"A", "b.md": b"B"})
    response = mentor(client).get(f"/api/packages/{PACKAGE_A}/activities/same")
    assert response.status_code == 422
    assert response.json()["error"] == "activity_ambiguous"
    assert "unique" in response.json()["message"]


@pytest.mark.parametrize(
    ("entries", "code"),
    [
        ({}, "body_missing"),
        ({"a.md": b"\xff\xfe\x00bad"}, "body_not_text"),
        ({"a.md": b"x" * (1024 * 1024 + 1)}, "body_too_large"),
    ],
)
def test_a_body_that_cannot_be_read_says_which_file_and_what_to_do(
    log_stream: io.StringIO,  # noqa: F811
    entries: dict[str, bytes],
    code: str,
) -> None:
    client, _ = small({"course.yaml": course_yaml(page("p1", "a.md")), **entries})
    response = mentor(client).get(f"/api/packages/{PACKAGE_A}/activities/p1")
    assert response.status_code == 422
    assert response.json()["error"] == code
    assert "a.md" in response.json()["message"]


def test_the_read_has_the_same_checks_as_the_outline(
    sample: tuple[TestClient, ZipPackages],  # noqa: F811
) -> None:
    client, packages = sample
    assert client.get(GUIDE).status_code == 401
    assert as_user(client, "learner").get(GUIDE).status_code == 403
    assert as_user(client, "mentor-b").get(GUIDE).status_code == 403
    assert ("export", PACKAGE_A) not in packages.calls
    assert as_user(client, "admin").get(GUIDE).status_code == 200
    for bad in (UNKNOWN, "not-an-id", str(PACKAGE_A).upper()):
        found = mentor(client).get(f"/api/packages/{bad}/activities/wk-01-guide")
        assert found.status_code == 404


# --- POST /api/render ---------------------------------------------------------------------------


def render(client: TestClient, payload: Any, **kwargs: Any) -> Any:
    headers = kwargs.pop("headers", HEADERS)
    return client.post(RENDER, json=payload, headers=headers, **kwargs)


def test_text_is_rendered_with_the_same_cleaning_as_the_preview(
    renderer: TestClient,
) -> None:
    text = '# Hello\n\n<script>alert(1)</script><b onclick="x()">bold</b>\n\n[a](javascript:x)'
    response = render(renderer, {"text": text})
    assert response.status_code == 200
    body = response.json()
    assert "<h1>Hello</h1>" in body["html"]
    for forbidden in ("<script", "onclick", 'href="javascript'):
        assert forbidden not in body["html"]
    assert body["removed"]  # what the cleaning took out is named
    assert response.headers["Cache-Control"] == "no-store"


def test_a_graded_assignments_marking_table_is_checked_against_its_points(
    renderer: TestClient,
) -> None:
    response = render(renderer, {"text": "No table here.", "assignment_points": 25})
    assert response.status_code == 200
    assert response.json()["problems"]  # a graded assignment needs its marking table
    assert render(renderer, {"text": "No table here."}).json()["problems"] == []


def test_nothing_is_stored_and_no_package_is_read(
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    client, packages = small(
        {"course.yaml": course_yaml(page("p1", "a.md")), "a.md": b"x"}
    )
    assert render(mentor(client), {"text": "hello"}).status_code == 200
    assert packages.calls == []


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": BASE_URL},  # no token
        {"X-LearnOps-CSRF": CSRF},  # no Origin
        {"X-LearnOps-CSRF": "x" * len(CSRF), "Origin": BASE_URL},  # wrong token
        {"X-LearnOps-CSRF": CSRF, "Origin": "https://evil.example.test"},  # other site
    ],
)
def test_a_render_without_the_right_token_and_origin_is_refused(
    renderer: TestClient, headers: dict[str, str]
) -> None:
    response = render(renderer, {"text": "hi"}, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"] == "csrf_refused"


def test_without_a_session_or_as_a_learner_nothing_is_rendered(
    renderer: TestClient,
) -> None:
    renderer.cookies.clear()
    assert render(renderer, {"text": "hi"}).status_code == 401
    assert render(as_user(renderer, "learner"), {"text": "hi"}).status_code == 403
    assert render(as_user(renderer, "admin"), {"text": "hi"}).status_code == 200


def test_the_role_is_checked_before_the_token(renderer: TestClient) -> None:
    response = render(as_user(renderer, "learner"), {"text": "hi"}, headers={})
    assert response.json()["error"] == "not_allowed"


@pytest.mark.parametrize(
    "payload",
    [
        [],
        "text",
        {},
        {"text": 5},
        {"text": None},
        {"text": "x", "assignment_points": "25"},
        {"text": "x", "assignment_points": True},
        {"text": "x", "assignment_points": -1},
        {"text": "x", "assignment_points": 2.5},
    ],
)
def test_a_body_in_the_wrong_form_is_a_400_with_what_to_do(
    renderer: TestClient, payload: Any
) -> None:
    response = render(renderer, payload)
    assert response.status_code == 400
    assert response.json()["error"] == "bad_request"


def test_text_that_is_not_json_is_a_400(renderer: TestClient) -> None:
    response = renderer.post(RENDER, content=b"not json", headers=HEADERS)
    assert response.status_code == 400


def test_the_text_is_capped_far_below_a_stored_body_and_the_cap_is_named(
    renderer: TestClient,
) -> None:
    ok = render(renderer, {"text": "a" * (64 * 1024)})
    assert ok.status_code == 200
    big = render(renderer, {"text": "a" * (64 * 1024 + 1)})
    assert big.status_code == 413
    assert big.json()["error"] == "render_too_large"
    assert "64 KB" in big.json()["message"]


def test_a_request_far_over_the_cap_is_refused_from_its_announced_size(
    renderer: TestClient,
) -> None:
    content = b"{" + b" " * (5 * 1024 * 1024) + b"}"
    assert renderer.post(RENDER, content=content, headers=HEADERS).status_code == 413


def test_a_request_with_no_length_is_a_411(renderer: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        yield b'{"text": "hi"}'

    response = renderer.post(RENDER, content=chunks(), headers=HEADERS)
    assert response.status_code == 411
    assert response.json()["error"] == "length_required"


def test_the_text_is_never_written_to_the_log(log_stream: io.StringIO) -> None:  # noqa: F811
    client, _ = small({"course.yaml": course_yaml(page("p1", "a.md")), "a.md": b"x"})
    marker = secrets.token_hex(8)  # made up for each run
    render(mentor(client), {"text": marker})
    mentor(client).get(f"/api/packages/{PACKAGE_A}/activities/p1")
    assert marker not in log_stream.getvalue()
    assert CSRF not in log_stream.getvalue()


def test_a_lone_surrogate_is_a_400_not_a_500(renderer: TestClient) -> None:
    """`\ud800` is valid JSON but cannot be written back as UTF-8, so the answer would have failed."""
    response = renderer.post(
        RENDER,
        content=b'{"text": "a\\ud800b"}',
        headers={**HEADERS, "Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"] == "bad_request"


def test_text_of_many_four_byte_characters_is_counted_in_bytes(
    renderer: TestClient,
) -> None:
    assert (
        render(renderer, {"text": "\U0001f600" * (16 * 1024)}).status_code == 200
    )  # exactly 64 KB
    assert render(renderer, {"text": "\U0001f600" * (16 * 1024 + 1)}).status_code == 413


def test_only_a_few_renders_run_at_once_and_the_next_is_told_to_wait(
    log_stream: io.StringIO,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from studio import activity_web

    started, release = threading.Semaphore(0), threading.Event()
    real = activity_web.render_page

    def slow(text: str, **kwargs: Any) -> Any:
        started.release()
        release.wait(10)
        return real(text, **kwargs)

    monkeypatch.setattr(activity_web, "render_page", slow)
    client, _ = small({"course.yaml": course_yaml(page("p1", "a.md")), "a.md": b"x"})
    answers: list[int] = []

    def send() -> None:
        answers.append(
            render(mentor(TestClient(client.app)), {"text": "hi"}).status_code
        )

    running = [
        threading.Thread(target=send)
        for _ in range(activity_web.MAX_CONCURRENT_RENDERS)
    ]
    for thread in running:
        thread.start()
    for _ in running:
        assert started.acquire(timeout=10)  # every slot is busy
    busy = render(mentor(client), {"text": "hi"})
    assert busy.status_code == 429
    assert busy.json()["error"] == "render_busy"
    assert (
        "try again" in busy.json()["message"].lower()
        or "choose preview" in busy.json()["message"].lower()
    )
    release.set()
    for thread in running:
        thread.join(10)
    assert answers == [200] * activity_web.MAX_CONCURRENT_RENDERS
    assert (
        render(mentor(client), {"text": "hi"}).status_code == 200
    )  # the slots are free again

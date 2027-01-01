"""FR-S-12 (slice 3b, design 15.5): ask for a draft and read drafts, over HTTP.

`POST /api/packages/{id}/practice-drafts` queues a draft and answers 202; `GET` lists a package's drafts and
reads one. The session and the course links are the fakes of the other route tests, and so is the queue:
what the worker makes of a draft is tested in test_practice_queue_sql.py. Test data only.
"""

from __future__ import annotations

import datetime
import io
import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from test_studio_packages_create import (
    HEADERS,
    SETTINGS_ENV,
    WritingPackages,
    as_user,
    make_client,
)
from test_studio_packages_web import (
    EMPTY_PACKAGE,
    PACKAGE_A,
    PACKAGE_B,
    FakeLinks,
    log_stream,  # noqa: F401
)

from studio.package_store import Author, Package, PackageStoreError
from studio.practice.store import Draft
from studio.practice.tasks import PracticeConflict, PracticeError, PracticeNotFound

ON = {**SETTINGS_ENV, "STUDIO_PRACTICE_ENABLED": "true"}
DRAFT = UUID("0d0d0d0d-0000-4000-8000-000000000001")
OTHER_DRAFT = UUID("0d0d0d0d-0000-4000-8000-000000000002")
WHEN = datetime.datetime(2026, 12, 30, 9, 30, tzinfo=datetime.timezone.utc)
URL = f"/api/packages/{PACKAGE_A}/practice-drafts"
BODY = {"week": "wk-01", "kind": "question_set"}
ITEM = {
    "id": "i1",
    "state": "pending",
    "content": {"question": "Why?", "correct_answer": "Because"},
}


def draft(draft_id: UUID = DRAFT, package_id: UUID = PACKAGE_A, **change: Any) -> Draft:
    values: dict[str, Any] = {
        "id": draft_id,
        "package_id": package_id,
        "package_version_id": UUID("77777777-0000-4000-8000-000000000001"),
        "week_slug": "wk-01",
        "kind": "question_set",
        "max_items": 3,
        "card": [ITEM],
        "state": "ready",
        "prompt_version": "studio_practice_question_set/v1",
        "provider": "local",
        "model": "lab-model",
        "failure": None,
        "requested_by": Author(iss="https://moodle.invalid", sub="mentor-1"),
        "reviewed_by": None,
        "created_at": WHEN,
        "reviewed_at": None,
        **change,
    }
    return Draft(**values)


class DraftingPackages(WritingPackages):
    """Keeps what was asked for, and answers reads with the drafts the test set."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[dict[str, Any]] = []
        self.drafts: dict[UUID, Draft] = {DRAFT: draft()}
        self.error: PackageStoreError | None = None
        self.refusal: PracticeError | None = None
        self.review_error: PackageStoreError | None = (
            None  # the store fails as the review is saved
        )
        self.reviewed: list[dict[str, Any]] = []

    def request_practice_draft(
        self,
        package: Package,
        week: str,
        kind: str,
        count: int,
        author: Author,
        *,
        context_id: str,
    ) -> UUID:
        if self.error:
            raise self.error
        assert package.current is not None
        self.asked.append(
            {
                "package": package.id,
                "version": package.current.id,
                "week": week,
                "kind": kind,
                "count": count,
                "sub": author.sub,
                "context": context_id,
            }
        )
        return OTHER_DRAFT

    def review_practice_item(
        self,
        package: Package,
        draft_id: UUID,
        item_id: str,
        action: str,
        reviewer: Author,
        *,
        context_id: str,
        content: Any = None,
    ) -> Draft:
        if self.review_error:
            raise self.review_error
        if self.refusal:
            raise self.refusal
        self.reviewed.append(
            {
                "package": package.id,
                "draft": draft_id,
                "item": item_id,
                "action": action,
                "sub": reviewer.sub,
                "context": context_id,
                "content": content,
            }
        )
        return self.drafts[draft_id]

    def list_practice_drafts(self, package_id: UUID) -> list[Draft]:
        if self.error:
            raise self.error
        return [d for d in self.drafts.values() if d.package_id == package_id]

    def find_practice_draft(self, draft_id: UUID) -> Draft | None:
        if self.error:
            raise self.error
        return self.drafts.get(draft_id)


@pytest.fixture
def packages() -> DraftingPackages:
    return DraftingPackages()


@pytest.fixture
def client(
    packages: DraftingPackages,
    log_stream: io.StringIO,  # noqa: F811
) -> Iterator[TestClient]:
    yield make_client(packages, FakeLinks(), ON)


def ask(
    client: TestClient,
    who: str = "mentor-a",
    body: Any = None,
    url: str = URL,
    headers: dict[str, str] | None = None,
) -> Any:
    as_user(client, who)
    content = (
        body if isinstance(body, bytes) else json.dumps(BODY if body is None else body)
    )
    return client.post(
        url,
        content=content,
        headers={
            "Content-Type": "application/json",
            **(HEADERS if headers is None else headers),
        },
    )


def read(client: TestClient, url: str = URL, who: str = "mentor-a") -> Any:
    as_user(client, who)
    return client.get(url)


# --- asking for a draft -----------------------------------------------------------------------


def test_a_mentor_queues_a_draft_and_gets_its_id_at_once(
    client: TestClient, packages: DraftingPackages
) -> None:
    response = ask(client)
    assert response.status_code == 202
    assert response.json() == {"id": str(OTHER_DRAFT), "state": "queued"}
    assert response.headers["cache-control"] == "no-store"
    (asked,) = packages.asked
    assert (asked["package"], asked["week"], asked["kind"]) == (
        PACKAGE_A,
        "wk-01",
        "question_set",
    )
    assert asked["version"] == UUID(
        "77777777-0000-4000-8000-000000000001"
    )  # the current version
    assert (asked["count"], asked["sub"], asked["context"]) == (3, "user-7", "42")


def test_the_number_asked_for_defaults_to_the_setting(
    packages: DraftingPackages,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    client = make_client(
        packages, FakeLinks(), {**ON, "STUDIO_PRACTICE_QUESTIONS": "5"}
    )
    assert ask(client).status_code == 202
    assert packages.asked[-1]["count"] == 5


def test_a_scenario_asks_for_at_least_three_scenes_whatever_the_setting(
    packages: DraftingPackages,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    client = make_client(
        packages, FakeLinks(), {**ON, "STUDIO_PRACTICE_QUESTIONS": "1"}
    )
    assert ask(client, body={**BODY, "kind": "branching"}).status_code == 202
    assert packages.asked[-1]["count"] == 3


def test_a_number_can_be_asked_for(
    client: TestClient, packages: DraftingPackages
) -> None:
    assert ask(client, body={**BODY, "count": 7}).status_code == 202
    assert packages.asked[-1]["count"] == 7


def test_an_administrator_may_ask_for_any_course(
    client: TestClient, packages: DraftingPackages
) -> None:
    assert (
        ask(
            client, who="admin", url=f"/api/packages/{PACKAGE_B}/practice-drafts"
        ).status_code
        == 202
    )


@pytest.mark.parametrize(
    "body",
    [
        {"week": "wk-01", "kind": "poem"},
        {"week": "wk-01"},
        {"kind": "question_set"},
        {"week": "Week 1", "kind": "question_set"},
        {"week": "", "kind": "question_set"},
        {"week": "../x", "kind": "question_set"},
        {"week": 1, "kind": "question_set"},
        {**BODY, "count": 0},
        {**BODY, "count": 11},
        {**BODY, "count": "3"},
        {**BODY, "count": 2.5},
        {**BODY, "count": True},
        {**BODY, "kind": "branching", "count": 2},
        ["wk-01", "question_set"],
        "wk-01",
    ],
)
def test_a_request_that_makes_no_sense_is_refused_and_nothing_is_queued(
    client: TestClient, packages: DraftingPackages, body: Any
) -> None:
    response = ask(client, body=body)
    assert response.status_code == 400
    assert response.json()["message"] and packages.asked == []


@pytest.mark.parametrize("raw", [b"", b"not json", b"{", b'{"week": NaN}x'])
def test_a_body_that_is_not_json_is_refused(
    client: TestClient, packages: DraftingPackages, raw: bytes
) -> None:
    assert ask(client, body=raw).status_code == 400
    assert packages.asked == []


def test_a_body_that_is_too_large_is_refused(
    client: TestClient, packages: DraftingPackages
) -> None:
    big = {**BODY, "padding": "x" * 10_000}
    assert ask(client, body=big).status_code == 413
    assert packages.asked == []


def test_the_refusal_for_a_wrong_kind_names_the_kinds(client: TestClient) -> None:
    message = ask(client, body={**BODY, "kind": "poem"}).json()["message"]
    assert (
        "question_set" in message
        and "branching" in message
        and "drag_and_drop" in message
    )


@pytest.mark.parametrize(
    ("who", "headers", "status"),
    [
        ("learner", None, 403),
        ("mentor-a", {"Origin": HEADERS["Origin"]}, 403),  # no CSRF token
        ("mentor-a", {**HEADERS, "Origin": "https://elsewhere.invalid"}, 403),
        ("mentor-b", None, 403),  # a mentor of another course
        ("mentor-unlinked", None, 403),
    ],
)
def test_who_may_not_ask(
    client: TestClient,
    packages: DraftingPackages,
    who: str,
    headers: dict[str, str] | None,
    status: int,
) -> None:
    assert ask(client, who=who, headers=headers).status_code == status
    assert packages.asked == []


def test_without_a_session_nothing_is_queued_or_read(
    client: TestClient, packages: DraftingPackages
) -> None:
    assert client.post(URL, json=BODY, headers=HEADERS).status_code == 401
    assert client.get(URL).status_code == 401
    assert client.get(f"{URL}/{DRAFT}").status_code == 401
    assert packages.asked == []


def test_another_courses_package_is_403_and_an_unknown_one_is_404(
    client: TestClient,
) -> None:
    other = ask(client, url=f"/api/packages/{PACKAGE_B}/practice-drafts")
    assert (other.status_code, other.json()["error"]) == (403, "other_course")
    for package_id in (
        "00000000-0000-4000-8000-0000000000ff",
        "not-an-id",
        str(PACKAGE_A).upper(),
    ):
        assert (
            ask(client, url=f"/api/packages/{package_id}/practice-drafts").status_code
            == 404
        )


def test_a_package_with_no_saved_version_cannot_be_drafted_from(
    client: TestClient, packages: DraftingPackages
) -> None:
    response = ask(client, url=f"/api/packages/{EMPTY_PACKAGE}/practice-drafts")
    assert (response.status_code, response.json()["error"]) == (409, "no_version")
    assert "Save" in response.json()["message"] and packages.asked == []


def test_a_database_that_is_away_is_a_503_with_a_sentence(
    client: TestClient, packages: DraftingPackages
) -> None:
    packages.error = PackageStoreError("database_unavailable", "The database is away.")
    response = ask(client)
    assert (response.status_code, response.json()["error"]) == (
        503,
        "database_unavailable",
    )


def test_a_source_that_cannot_draft_is_a_503(log_stream: io.StringIO) -> None:  # noqa: F811
    from test_studio_packages_web import FakePackages

    client = make_client(FakePackages(), FakeLinks(), ON)  # type: ignore[arg-type]
    response = ask(client)
    assert (response.status_code, response.json()["error"]) == (
        503,
        "practice_not_configured",
    )


# --- with practice off ------------------------------------------------------------------------


def test_with_practice_off_every_route_is_404(
    packages: DraftingPackages,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    client = make_client(packages, FakeLinks(), SETTINGS_ENV)
    assert ask(client).status_code == 404
    assert read(client).status_code == 404
    assert read(client, f"{URL}/{DRAFT}").status_code == 404
    assert packages.asked == []


# --- reading drafts ---------------------------------------------------------------------------


def test_the_list_gives_each_draft_without_its_card(client: TestClient) -> None:
    response = read(client)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    (item,) = response.json()["drafts"]
    assert item == {
        "id": str(DRAFT),
        "week": "wk-01",
        "kind": "question_set",
        "state": "ready",
        "count": 3,
        "items": 1,
        "failure": None,
        "created_at": "2026-12-30T09:30:00+00:00",
    }


def test_one_draft_gives_its_card_and_where_it_came_from(client: TestClient) -> None:
    response = read(client, f"{URL}/{DRAFT}")
    assert response.status_code == 200
    body = response.json()
    assert body["card"] == [ITEM]
    assert (body["prompt_version"], body["provider"], body["model"]) == (
        "studio_practice_question_set/v1",
        "local",
        "lab-model",
    )
    assert "requested_by" not in body and "sub" not in json.dumps(
        body
    )  # nobody's identity


def test_a_failed_draft_says_why(
    client: TestClient, packages: DraftingPackages
) -> None:
    packages.drafts[DRAFT] = draft(
        state="failed", card=[], failure="The model could not make a usable draft."
    )
    body = read(client, f"{URL}/{DRAFT}").json()
    assert (body["state"], body["failure"], body["card"]) == (
        "failed",
        "The model could not make a usable draft.",
        [],
    )


def test_a_draft_of_another_package_or_an_unknown_one_is_404(
    client: TestClient, packages: DraftingPackages
) -> None:
    packages.drafts[OTHER_DRAFT] = draft(OTHER_DRAFT, package_id=EMPTY_PACKAGE)
    assert read(client, f"{URL}/{OTHER_DRAFT}").status_code == 404
    assert (
        read(client, f"{URL}/0d0d0d0d-0000-4000-8000-0000000000ff").status_code == 404
    )
    assert read(client, f"{URL}/not-an-id").status_code == 404


@pytest.mark.parametrize("who", ["learner", "mentor-b", "mentor-unlinked"])
def test_who_may_not_read(client: TestClient, who: str) -> None:
    assert read(client, who=who).status_code == 403
    assert read(client, f"{URL}/{DRAFT}", who=who).status_code == 403


def test_a_draft_read_logs_no_card_text(
    client: TestClient,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    read(client, f"{URL}/{DRAFT}")
    ask(client)
    assert (
        "Why?" not in log_stream.getvalue() and "Because" not in log_stream.getvalue()
    )


# --- reviewing an item: keep, drop, edit (slice 3b-ii) ------------------------------------------

ONE = f"{URL}/{DRAFT}"
NEW = {
    "question": "A better question?",
    "correct_answer": "An answer",
    "distractors": ["One", "Two"],
    "explanation": "Because.",
}


def review(
    client: TestClient,
    action: str,
    body: Any = None,
    who: str = "mentor-a",
    url: str | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    """`keep` and `drop` are POSTs to their own address; `edit` is a PATCH of the draft."""
    as_user(client, who)
    default = {"item_id": "i1", **({"content": NEW} if action == "edit" else {})}
    content = (
        body
        if isinstance(body, bytes)
        else json.dumps(default if body is None else body)
    )
    send = client.patch if action == "edit" else client.post
    address = url or (ONE if action == "edit" else f"{ONE}/{action}")
    return send(
        address,
        content=content,
        headers={
            "Content-Type": "application/json",
            **(HEADERS if headers is None else headers),
        },
    )


ACTIONS = ["keep", "drop", "edit"]


@pytest.mark.parametrize("action", ACTIONS)
def test_a_mentor_reviews_an_item_and_gets_the_draft_back(
    client: TestClient, packages: DraftingPackages, action: str
) -> None:
    response = review(client, action)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["card"] == [ITEM] and response.json()["id"] == str(DRAFT)
    (done,) = packages.reviewed
    assert (done["package"], done["draft"], done["item"], done["action"]) == (
        PACKAGE_A,
        DRAFT,
        "i1",
        action,
    )
    assert (done["sub"], done["context"]) == (
        "user-7",
        "42",
    )  # the session's, not the body's
    assert done["content"] == (NEW if action == "edit" else None)


@pytest.mark.parametrize("action", ACTIONS)
def test_the_reviewer_is_the_session_never_the_body(
    client: TestClient, packages: DraftingPackages, action: str
) -> None:
    body = {"item_id": "i1", "content": NEW, "reviewer": "someone-else", "sub": "x"}
    assert review(client, action, body=body).status_code == 200
    assert packages.reviewed[0]["sub"] == "user-7"


def test_an_administrator_may_review_in_any_course(
    client: TestClient, packages: DraftingPackages
) -> None:
    packages.drafts[OTHER_DRAFT] = draft(OTHER_DRAFT, package_id=PACKAGE_B)
    url = f"/api/packages/{PACKAGE_B}/practice-drafts/{OTHER_DRAFT}/keep"
    assert review(client, "keep", who="admin", url=url).status_code == 200


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize(
    ("who", "headers", "status"),
    [
        ("learner", None, 403),
        ("mentor-a", {"Origin": HEADERS["Origin"]}, 403),  # no CSRF token
        ("mentor-a", {**HEADERS, "Origin": "https://elsewhere.invalid"}, 403),
        ("mentor-b", None, 403),  # a mentor of another course
        ("mentor-unlinked", None, 403),
    ],
)
def test_who_may_not_review(
    client: TestClient,
    packages: DraftingPackages,
    action: str,
    who: str,
    headers: dict[str, str] | None,
    status: int,
) -> None:
    assert review(client, action, who=who, headers=headers).status_code == status
    assert packages.reviewed == []


def test_without_a_session_nothing_is_reviewed(
    client: TestClient, packages: DraftingPackages
) -> None:
    body = {"item_id": "i1"}
    assert client.post(f"{ONE}/keep", json=body, headers=HEADERS).status_code == 401
    assert client.post(f"{ONE}/drop", json=body, headers=HEADERS).status_code == 401
    assert client.patch(ONE, json=body, headers=HEADERS).status_code == 401
    assert packages.reviewed == []


@pytest.mark.parametrize("action", ACTIONS)
def test_with_practice_off_a_review_is_404(
    packages: DraftingPackages,
    log_stream: io.StringIO,  # noqa: F811
    action: str,
) -> None:
    client = make_client(packages, FakeLinks(), SETTINGS_ENV)
    assert review(client, action).status_code == 404
    assert packages.reviewed == []


@pytest.mark.parametrize("action", ACTIONS)
def test_a_draft_of_another_package_or_an_unknown_one_cannot_be_reviewed(
    client: TestClient, packages: DraftingPackages, action: str
) -> None:
    packages.drafts[OTHER_DRAFT] = draft(OTHER_DRAFT, package_id=EMPTY_PACKAGE)
    suffix = "" if action == "edit" else f"/{action}"
    for draft_id in (
        OTHER_DRAFT,
        "0d0d0d0d-0000-4000-8000-0000000000ff",
        "not-an-id",
        str(DRAFT).upper(),
    ):
        response = review(client, action, url=f"{URL}/{draft_id}{suffix}")
        assert response.status_code == 404, draft_id
    assert packages.reviewed == []


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"item_id": 1},
        {"item_id": None},
        {"item_id": ""},
        {"item_id": "I1"},
        {"item_id": "i1; drop table"},
        {"item_id": "i" + "1" * 40},
        {"item_id": "item-1"},
        {"id": "i1"},
        ["i1"],
        "i1",
    ],
)
def test_a_review_that_names_no_item_is_refused_in_words(
    client: TestClient, packages: DraftingPackages, action: str, body: Any
) -> None:
    body = (
        body
        if not isinstance(body, dict) or action != "edit"
        else {**body, "content": NEW}
    )
    response = review(client, action, body=body)
    assert response.status_code == 400 and "item_id" in response.json()["message"]
    assert packages.reviewed == []


@pytest.mark.parametrize("content", [None, [], "text", 3, True])
def test_an_edit_without_a_new_item_is_refused(
    client: TestClient, packages: DraftingPackages, content: Any
) -> None:
    response = review(client, "edit", body={"item_id": "i1", "content": content})
    assert response.status_code == 400 and "content" in response.json()["message"]
    response = review(client, "edit", body={"item_id": "i1"})
    assert response.status_code == 400 and packages.reviewed == []


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("raw", [b"", b"not json", b"{", b'{"item_id": NaN}x'])
def test_a_review_body_that_is_not_json_is_refused(
    client: TestClient, packages: DraftingPackages, action: str, raw: bytes
) -> None:
    assert review(client, action, body=raw).status_code == 400
    assert packages.reviewed == []


def test_the_body_of_a_choice_is_small_and_an_edited_item_may_be_larger(
    client: TestClient, packages: DraftingPackages
) -> None:
    padded = {"item_id": "i1", "padding": "x" * 10_000}
    assert review(client, "keep", body=padded).status_code == 413
    assert review(client, "drop", body=padded).status_code == 413
    roomy = {"item_id": "i1", "content": {**NEW, "explanation": "y" * 10_000}}
    assert (
        review(client, "edit", body=roomy).status_code == 200
    )  # the route passes it on
    huge = {"item_id": "i1", "content": {**NEW, "explanation": "y" * 40_000}}
    assert review(client, "edit", body=huge).status_code == 413
    assert len(packages.reviewed) == 1


@pytest.mark.parametrize(
    ("refusal", "status"),
    [
        (PracticeNotFound("There is no item i9 in this draft."), 404),
        (PracticeConflict("This draft is approved, so it cannot be changed."), 409),
        (PracticeError("Your change does not fit the question_set format."), 400),
    ],
)
@pytest.mark.parametrize("action", ACTIONS)
def test_a_refusal_of_the_store_is_an_answer_with_its_sentence(
    client: TestClient,
    packages: DraftingPackages,
    action: str,
    refusal: PracticeError,
    status: int,
) -> None:
    packages.refusal = refusal
    response = review(client, action)
    assert response.status_code == status
    assert response.json()["message"] == str(refusal)


@pytest.mark.parametrize(
    ("code", "status"), [("database_unavailable", 503), ("audit_failed", 503)]
)
def test_a_store_that_cannot_write_is_an_answer_with_a_sentence(
    client: TestClient, packages: DraftingPackages, code: str, status: int
) -> None:
    packages.review_error = PackageStoreError(code, "A sentence.")
    response = review(client, "keep")
    assert (response.status_code, response.json()["error"]) == (status, code)
    assert response.json()["message"] == "A sentence." and packages.reviewed == []


def test_a_source_that_cannot_review_is_a_503(log_stream: io.StringIO) -> None:  # noqa: F811
    from test_studio_packages_web import FakePackages

    client = make_client(FakePackages(), FakeLinks(), ON)  # type: ignore[arg-type]
    for action in ACTIONS:
        response = review(client, action)
        assert (response.status_code, response.json()["error"]) == (
            503,
            "practice_not_configured",
        )


def test_a_review_logs_no_item_text(
    client: TestClient,
    log_stream: io.StringIO,  # noqa: F811
) -> None:
    review(client, "edit")
    review(client, "keep")
    assert "better question" not in log_stream.getvalue()
    assert "An answer" not in log_stream.getvalue()

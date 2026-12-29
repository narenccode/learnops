"""GET /api/courses/{course}/flags/{flag}/matches without a database (FR-G-04; design §3.1, §6.1;
PRD C3.11, SEC-02).

The session, the course link and the store are fakes; the course checks are the real ones of #411.
The answer holds file paths and line ranges only, never text or hashes. Test data only.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import (
    ADMIN,
    BASE,
    COOKIE,
    LINK,
    MENTOR,
    Links,
    Sessions,
    assert_refused,
)

from gateway_session import SESSION_COOKIE, Principal
from grading.similarity.fingerprint import Fingerprint, Mark
from grading.web.app import create_app, unguarded_routes
from grading.web.config import WebSettings
from grading.web.course_access import CourseAccess
from grading.web.matches_route import (
    MAX_FILES,
    MAX_PATH,
    MAX_RANGES,
    Matched,
    MatchesDown,
    Side,
    compare_sides,
)

FLAG = uuid.UUID("7a1c0d52-3b5e-4c1f-9d61-2f0c8e4b9a10")
A, B = uuid.UUID(int=1), uuid.UUID(int=2)


def fingerprint(*marks: tuple[int, str, int]) -> dict[str, Any]:
    return Fingerprint(tuple(Mark(*m) for m in marks)).to_json()


class Store:
    def __init__(self, outcome: Any = None) -> None:
        self.outcome = (
            outcome
            if outcome is not None
            else Matched(
                FLAG,
                "code",
                (Side(A, (("a.py", ((3, 9),)),)), Side(B, (("b.py", ((1, 7),)),))),
                False,
            )
        )
        self.asked: list[tuple[CourseAccess, uuid.UUID]] = []
        self.down = False

    def matches(self, access: CourseAccess, flag_id: uuid.UUID) -> Any:
        self.asked.append((access, flag_id))
        if self.down:
            raise MatchesDown()
        return self.outcome


def client(principal: Principal = MENTOR, store: Store | None = None) -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE),
        sessions=Sessions(principal),
        course_links=Links(),
        matches=store,
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def get(web: TestClient, flag: str = str(FLAG), course: str = "6") -> Any:
    return web.get(f"/api/courses/{course}/flags/{flag}/matches")


# --- the route -----------------------------------------------------------------------------------


@pytest.mark.parametrize("principal", [MENTOR, ADMIN], ids=["mentor", "administrator"])
def test_the_answer_has_paths_and_line_ranges_for_each_side_and_nothing_else(
    principal: Principal,
) -> None:
    store = Store()
    response = get(client(principal, store))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "flag": str(FLAG),
        "kind": "code",
        "available": True,
        "truncated": False,
        "sides": [
            {"version": str(A), "files": [{"path": "a.py", "ranges": [[3, 9]]}]},
            {"version": str(B), "files": [{"path": "b.py", "ranges": [[1, 7]]}]},
        ],
    }
    assert store.asked == [
        (CourseAccess(principal, LINK), FLAG)
    ]  # the course is from the link


def test_a_flag_whose_fingerprints_are_gone_is_not_available_never_no_match() -> None:
    body = get(client(store=Store(Matched(FLAG, "code", None, False)))).json()
    assert body["available"] is False and body["sides"] == []


def test_a_flag_of_another_course_is_not_found() -> None:
    assert_refused(get(client(store=Store("not_found"))), 404, "flag_not_found")


@pytest.mark.parametrize("flag", ["1", "not-a-uuid", "7a1c0d52"])
def test_a_flag_id_that_cannot_exist_is_not_found_and_the_store_is_not_asked(
    flag: str,
) -> None:
    store = Store()
    assert_refused(get(client(store=store), flag=flag), 404, "flag_not_found")
    assert store.asked == []


def test_another_course_in_the_url_is_refused_before_the_store() -> None:
    store = Store()
    assert_refused(get(client(store=store), course="7"), 404, "course_not_found")
    assert store.asked == []


def test_without_a_database_it_is_a_503() -> None:
    assert_refused(get(client(store=None)), 503, "database_not_configured")


def test_a_database_that_does_not_answer_is_a_503() -> None:
    store = Store()
    store.down = True
    assert_refused(get(client(store=store)), 503, "database_unavailable")


def test_the_route_has_both_checks_and_changes_nothing() -> None:
    app = create_app(WebSettings(gateway_base_url=BASE), matches=Store())
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/courses/{course}/flags/{flag}/matches" in paths
    assert unguarded_routes(app) == []
    assert (
        client(store=Store()).post(f"/api/courses/6/flags/{FLAG}/matches").status_code
        == 405
    )


# --- the ranges ----------------------------------------------------------------------------------


def test_each_side_gets_its_own_lines_of_the_shared_hashes() -> None:
    # Hash 1 and 2 are shared; side A has them on lines 3 and 4, side B on lines 10 and 11.
    first = fingerprint((1, "a.py", 3), (2, "a.py", 4), (9, "a.py", 50))
    second = fingerprint((1, "b.py", 10), (2, "b.py", 11), (8, "b.py", 60))
    result = compare_sides(A, first, B, second)
    assert result is not None
    sides, truncated = result
    assert truncated is False
    assert sides[0] == Side(A, (("a.py", ((3, 4),)),))
    assert sides[1] == Side(B, (("b.py", ((10, 11),)),))


def test_nothing_shared_is_an_empty_list_on_each_side_not_unavailable() -> None:
    result = compare_sides(
        A, fingerprint((1, "a.py", 1)), B, fingerprint((2, "b.py", 1))
    )
    assert result is not None and result[0] == (Side(A, ()), Side(B, ()))


@pytest.mark.parametrize(
    "bad", [None, {}, {"hashes": "x"}, {"hashes": [[1, "a", "x"]]}, [], 7]
)
def test_a_missing_or_damaged_fingerprint_is_not_available(bad: Any) -> None:
    good = fingerprint((1, "a.py", 1))
    assert compare_sides(A, bad, B, good) is None
    assert compare_sides(A, good, B, bad) is None


def test_files_are_capped_and_the_answer_says_so() -> None:
    marks = [(n, f"f{n:03d}.py", 1) for n in range(MAX_FILES + 5)]
    result = compare_sides(A, fingerprint(*marks), B, fingerprint(*marks))
    assert result is not None
    sides, truncated = result
    assert truncated is True
    assert len(sides[0].files) == len(sides[1].files) == MAX_FILES
    assert [p for p, _ in sides[0].files] == sorted(p for p, _ in sides[0].files)


def test_ranges_per_file_are_capped_and_the_answer_says_so() -> None:
    marks = [
        (n, "big.py", n * 10) for n in range(MAX_RANGES + 4)
    ]  # far apart: one range each
    result = compare_sides(A, fingerprint(*marks), B, fingerprint(*marks))
    assert result is not None
    sides, truncated = result
    assert truncated is True and len(sides[0].files[0][1]) == MAX_RANGES


def test_exactly_the_caps_is_not_truncated() -> None:
    marks = [(n, f"f{n:03d}.py", n * 10) for n in range(MAX_FILES)]
    result = compare_sides(A, fingerprint(*marks), B, fingerprint(*marks))
    assert result is not None and result[1] is False
    marks = [(n, "one.py", n * 10) for n in range(MAX_RANGES)]
    result = compare_sides(A, fingerprint(*marks), B, fingerprint(*marks))
    assert result is not None and result[1] is False


def test_a_long_path_is_cut_and_the_answer_says_so() -> None:
    long = "d/" * 300 + "x.py"
    result = compare_sides(A, fingerprint((1, long, 1)), B, fingerprint((1, "b.py", 1)))
    assert result is not None
    sides, truncated = result
    assert truncated is True and len(sides[0].files[0][0]) == MAX_PATH
    assert sides[0].files[0][0] == long[:MAX_PATH]


def test_the_answer_never_carries_a_hash() -> None:
    first = fingerprint((123456789, "a.py", 1))
    result = compare_sides(A, first, B, first)
    assert result is not None
    assert "123456789" not in repr(result)

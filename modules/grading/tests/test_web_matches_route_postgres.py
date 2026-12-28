"""Where a flagged pair matches, against PostgreSQL 16 (FR-G-04; design §3.1, §6.1; PRD C3.11).

`PostgresMatches` on the migrated throwaway database, through the real app. Skipped without
TEST_DATABASE_URL. Test data only: the fingerprints are made-up hashes with paths and lines.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_web_course_access import BASE, COOKIE, MENTOR, Links, Sessions
from test_web_review_route_postgres import URL, database, db, version

from gateway_session import SESSION_COOKIE
from grading.web.app import create_app
from grading.web.config import WebSettings
from grading.web.matches_route import PostgresMatches

__all__ = ["database", "db"]  # the fixtures, shared with the review tests
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
METHOD = "winnow1-k7-w4-code1"


def flag(db: Any, one: uuid.UUID, other: uuid.UUID, kind: str = "code") -> uuid.UUID:
    a, b = sorted((one, other))
    return db.execute(
        "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, kind, "
        "method_version) VALUES (%s, %s, 0.9, 0.5, %s, %s) RETURNING id",
        (a, b, kind, METHOD),
    ).fetchone()[0]


def prints(
    db: Any,
    version_id: uuid.UUID,
    marks: list[tuple[int, str, int]],
    kind: str = "code",
    status: str = "ok",
) -> None:
    value = {"hashes": [list(m) for m in marks]} if status == "ok" else {}
    db.execute(
        "INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, "
        "fingerprint, status) VALUES (%s, %s, %s, %s::jsonb, %s)",
        (version_id, kind, METHOD, json.dumps(value), status),
    )


def client() -> TestClient:
    app = create_app(
        WebSettings(gateway_base_url=BASE, database_url=URL),
        sessions=Sessions(MENTOR),
        course_links=Links(),
        matches=PostgresMatches(URL, 5.0),
    )
    web = TestClient(app)
    web.cookies.set(SESSION_COOKIE, COOKIE)
    return web


def matches(flag_id: uuid.UUID) -> Any:
    return client().get(f"/api/courses/6/flags/{flag_id}/matches")


def test_the_files_and_lines_of_each_side_come_from_the_stored_fingerprints(
    db: Any,
) -> None:
    one, two = version(db, learner=6101), version(db, learner=6102)
    first, second = sorted((one, two))
    prints(db, first, [(1, "src/a.py", 3), (2, "src/a.py", 4), (9, "src/a.py", 80)])
    prints(db, second, [(1, "lib/b.py", 10), (2, "lib/b.py", 11), (7, "lib/b.py", 90)])
    response = matches(flag(db, one, two))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "flag": response.json()["flag"],
        "kind": "code",
        "available": True,
        "truncated": False,
        "sides": [
            {
                "version": str(first),
                "files": [{"path": "src/a.py", "ranges": [[3, 4]]}],
            },
            {
                "version": str(second),
                "files": [{"path": "lib/b.py", "ranges": [[10, 11]]}],
            },
        ],
    }
    assert "hashes" not in response.text


def test_a_report_flag_reads_the_report_fingerprints_not_the_code_ones(db: Any) -> None:
    one, two = version(db, learner=6201), version(db, learner=6202)
    for v in (one, two):
        prints(db, v, [(5, "report", 2)], kind="report")
        prints(db, v, [(6, "code.py", 1)], kind="code")
    body = matches(flag(db, one, two, kind="report")).json()
    assert body["kind"] == "report"
    assert [f["path"] for s in body["sides"] for f in s["files"]] == [
        "report",
        "report",
    ]


def test_a_side_with_no_fingerprint_row_is_not_available_never_no_match(
    db: Any,
) -> None:
    one, two = version(db, learner=6301), version(db, learner=6302)
    prints(
        db, min(one, two), [(1, "a.py", 1)]
    )  # the other side has none (retention, or never checked)
    body = matches(flag(db, one, two)).json()
    assert body["available"] is False and body["sides"] == []


@pytest.mark.parametrize("bad_side", [0, 1], ids=["first side", "second side"])
def test_a_not_checked_row_on_either_side_is_not_available_too(
    db: Any, bad_side: int
) -> None:
    ones = sorted(
        (
            version(db, learner=6401 + bad_side * 10),
            version(db, learner=6402 + bad_side * 10),
        )
    )
    for index, version_id in enumerate(ones):
        if index == bad_side:
            prints(db, version_id, [], status="not_checked")
        else:
            prints(db, version_id, [(1, "a.py", 1)])
    assert matches(flag(db, ones[0], ones[1])).json()["available"] is False


@pytest.mark.parametrize("bad_side", [0, 1], ids=["first side", "second side"])
def test_a_fingerprint_of_another_method_on_either_side_is_not_read(
    db: Any, bad_side: int
) -> None:
    ones = sorted(
        (
            version(db, learner=6501 + bad_side * 10),
            version(db, learner=6502 + bad_side * 10),
        )
    )
    for version_id in ones:
        prints(db, version_id, [(1, "a.py", 1)])
    db.execute(
        "UPDATE grading.similarity_fingerprint SET method_version = 'winnow1-k5-w4-code1' "
        "WHERE version_id = %s",
        (ones[bad_side],),
    )
    assert matches(flag(db, ones[0], ones[1])).json()["available"] is False


def test_another_courses_flag_is_not_found(db: Any) -> None:
    one, two = version(db, course=7), version(db, course=7, learner=22)
    prints(db, one, [(1, "a.py", 1)])
    prints(db, two, [(1, "a.py", 1)])
    response = matches(flag(db, one, two))
    assert response.status_code == 404 and response.json()["code"] == "flag_not_found"


def test_a_flag_that_does_not_exist_is_not_found(db: Any) -> None:
    assert matches(uuid.uuid4()).status_code == 404


def test_the_routes_own_connection_cannot_write(
    db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from grading.web import matches_route

    one, two = version(db, learner=6601), version(db, learner=6602)
    flag_id = flag(db, one, two)
    before = db.execute("SELECT count(*) FROM grading.similarity_flag").fetchone()[0]

    def try_to_write(conn: Any, access: Any, flag_id: Any) -> Any:
        conn.execute(
            "DELETE FROM grading.similarity_flag"
        )  # refused: read-only session

    monkeypatch.setattr(matches_route, "read_matches", try_to_write)
    assert (
        matches(flag_id).status_code == 503
    )  # the write failed, so the answer is "unavailable"
    assert (
        db.execute("SELECT count(*) FROM grading.similarity_flag").fetchone()[0]
        == before
    )

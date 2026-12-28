"""The checker's web API (FR-C-09): sessions, course isolation, CSRF, uploads and the audit entry.

The database is faked here; `test_runs.py` covers the SQL on PostgreSQL.
"""

from __future__ import annotations

import datetime
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from checker import runs, uploads, web
from checker.errors import UsageError
from fastapi.testclient import TestClient
from gateway_session import SESSION_COOKIE, AccessRefused, Principal
from lti.gateway.csrf import csrf_token
from test_runs import URL, db, needs_database  # noqa: F401 - the same empty database

ORIGIN = "https://lms.test"
TOKEN = csrf_token("good")  # derived from the session cookie, as the gateway does
GOOD = {"Origin": ORIGIN, "X-LearnOps-CSRF": TOKEN}
BACKUP = b"\x1f\x8b" + b"synthetic"
MENTOR = Principal("https://lms.test", "7", "mentor", "42", "Course")


class Sessions:
    def __init__(self, principal: Principal) -> None:
        self.principal = principal

    def session(self, cookie: str) -> Principal:
        if cookie != "good":
            raise AccessRefused(401, "session_ended", "ended")
        return self.principal


class Connection:
    def __init__(self) -> None:
        self.statements: list[tuple[str, Any]] = []
        self.fail = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def execute(self, query: str, params: Any = None) -> None:
        if self.fail:
            raise psycopg.OperationalError("down")
        self.statements.append((query, params))


class Store:
    """The queue and the audit table."""

    def __init__(self) -> None:
        self.connection = Connection()
        self.runs: list[runs.Run] = []

    def create(
        self, _: Any, source: runs.Source, day: datetime.date, owner: runs.Owner
    ) -> UUID:
        now = datetime.datetime.now(datetime.UTC)
        run = runs.Run(uuid4(), source, "queued", "0", day, None, owner, now)
        self.runs.append(run)
        return run.id

    def mine(self, iss: str, context_id: str) -> list[runs.Run]:
        return [
            r
            for r in self.runs
            if r.owner and (r.owner.iss, r.owner.context_id) == (iss, context_id)
        ]

    @contextmanager
    def connect(self) -> Iterator[Connection]:
        yield self.connection


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    store = Store()
    monkeypatch.setenv("SITE_TIMEZONE", "Asia/Kolkata")
    monkeypatch.setattr(runs, "create", store.create)
    monkeypatch.setattr(
        runs,
        "list_for_course",
        lambda _, *, iss, context_id: store.mine(iss, context_id),
    )
    monkeypatch.setattr(
        runs,
        "get_for_course",
        lambda _, run_id, *, iss, context_id: next(
            (r for r in store.mine(iss, context_id) if r.id == run_id), None
        ),
    )
    monkeypatch.setattr(
        runs,
        "waiting_uploads",
        lambda _: {
            r.source.upload for r in store.runs if r.status in ("queued", "running")
        },
    )
    return store


def client(
    store: Store, tmp_path: Path, principal: Principal = MENTOR, *, limit: int = 1024
) -> TestClient:
    settings = web.WebSettings(
        "postgresql://unused",
        tmp_path,
        "http://127.0.0.1:1",
        ORIGIN,
        max_upload_bytes=limit,
    )
    app = web.create_app(settings, sessions=Sessions(principal), connect=store.connect)
    made = TestClient(app)
    made.cookies.set(SESSION_COOKIE, "good")
    return made


def upload(
    made: TestClient,
    data: bytes = BACKUP,
    name: str = "course.mbz",
    headers: Any = GOOD,
) -> Any:
    return made.post("/api/runs", files={"backup": (name, data)}, headers=headers)


def test_health_needs_no_session(store: Store, tmp_path: Path) -> None:
    made = client(store, tmp_path)
    made.cookies.clear()
    assert made.get("/health").status_code == 200


@pytest.mark.parametrize("path", ["/api/session", "/api/runs", f"/api/runs/{uuid4()}"])
def test_every_other_route_needs_a_session(
    store: Store, tmp_path: Path, path: str
) -> None:
    made = client(store, tmp_path)
    made.cookies.clear()
    assert made.get(path).status_code == 401
    assert upload(made).status_code == 401
    assert not store.runs and not list(tmp_path.iterdir())


def test_the_session_view_gives_the_page_its_token_and_no_identity(
    store: Store, tmp_path: Path
) -> None:
    answer = client(store, tmp_path).get("/api/session")
    assert answer.json() == {
        "role": "mentor",
        "course": {"id": "42", "title": "Course"},
        "csrf_token": TOKEN,
    }
    assert answer.headers["Cache-Control"] == "no-store"


def test_an_upload_is_queued_for_the_course_and_audited(
    store: Store, tmp_path: Path
) -> None:
    answer = upload(client(store, tmp_path))
    assert answer.status_code == 202, answer.text
    [run] = store.runs
    assert answer.json() == {"id": str(run.id), "status": "queued"}
    assert run.owner == runs.Owner("https://lms.test", "42", "7")
    [stored] = tmp_path.iterdir()
    assert stored.name == run.source.upload and stored.read_bytes() == BACKUP
    [(query, params)] = store.connection.statements
    assert "shared.audit_log" in query and "run.queue" in str(params)


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": ORIGIN},
        {"X-LearnOps-CSRF": TOKEN},
        {"Origin": "https://evil.test", "X-LearnOps-CSRF": TOKEN},
        {"Origin": ORIGIN, "X-LearnOps-CSRF": "b" * 64},
    ],
)
def test_an_upload_without_the_right_token_and_origin_is_refused(
    store: Store, tmp_path: Path, headers: dict[str, str]
) -> None:
    answer = upload(client(store, tmp_path), headers=headers)
    assert answer.status_code == 403 and answer.json()["error"] == "csrf_refused"
    assert not store.runs and not list(tmp_path.iterdir())


def test_another_session_s_token_does_not_pass(store: Store, tmp_path: Path) -> None:
    headers = {"Origin": ORIGIN, "X-LearnOps-CSRF": csrf_token("another-session")}
    assert upload(client(store, tmp_path), headers=headers).status_code == 403
    assert not store.runs and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("data", "name", "status", "code"),
    [
        (b"\x1f\x8b" + b"x" * 2000, "course.mbz", 413, "upload_too_large"),
        (b"\x1f\x8b" + b"x" * 200_000, "course.mbz", 413, "upload_too_large"),
        (b"plain text", "course.mbz", 400, "upload_not_mbz"),
        (BACKUP, "course.zip", 400, "upload_not_mbz"),
        (b"", "course.mbz", 400, "upload_empty"),
    ],
    ids=["over-the-limit", "far-over", "not-gzip", "wrong-suffix", "empty"],
)
def test_a_wrong_upload_says_why_and_leaves_nothing(
    store: Store, tmp_path: Path, data: bytes, name: str, status: int, code: str
) -> None:
    answer = upload(client(store, tmp_path), data, name)
    assert (answer.status_code, answer.json()["error"]) == (status, code)
    assert not store.runs and not list(tmp_path.iterdir())


def test_a_form_without_the_file_is_refused(store: Store, tmp_path: Path) -> None:
    answer = client(store, tmp_path).post(
        "/api/runs", data={"backup": "text"}, headers=GOOD
    )
    assert answer.status_code == 400 and answer.json()["error"] == "upload_missing"


def test_an_audit_failure_keeps_no_upload(store: Store, tmp_path: Path) -> None:
    store.connection.fail = True
    answer = upload(client(store, tmp_path))
    assert answer.status_code == 503 and answer.json()["error"] == "storage_unavailable"
    assert not list(tmp_path.iterdir())


def test_a_mentor_reads_only_their_own_course(store: Store, tmp_path: Path) -> None:
    run_id = upload(client(store, tmp_path)).json()["id"]
    mine = client(store, tmp_path).get(f"/api/runs/{run_id}").json()
    assert mine["name"] == "course.mbz" and mine["results"] is None
    assert not {"upload", "sub", "started_by_sub"} & set(mine)
    other = Principal("https://lms.test", "8", "mentor", "43", None)
    elsewhere = client(store, tmp_path, other)
    assert elsewhere.get("/api/runs").json() == {"runs": []}
    for wanted in (run_id, str(uuid4()), "not-a-run"):
        answer = elsewhere.get(f"/api/runs/{wanted}")
        assert answer.status_code == 404 and answer.json()["error"] == "run_not_found"


def test_a_missing_setting_names_the_setting(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="CHECKER_DATABASE_URL"):
        web.load_settings({"CHECKER_UPLOAD_DIR": str(tmp_path)})


def test_settings_do_not_show_the_database_address(tmp_path: Path) -> None:
    settings = web.load_settings(
        {
            "CHECKER_UPLOAD_DIR": str(tmp_path),
            "CHECKER_DATABASE_URL": "postgresql://checker:CHANGE_ME@db/learnops",
            "CHECKER_LTI_GATEWAY_URL": "http://127.0.0.1:8000",
            "GATEWAY_BASE_URL": ORIGIN,
        }
    )
    assert "CHANGE_ME" not in repr(settings)
    assert settings.max_upload_bytes == 50 * 1024 * 1024


@needs_database
def test_on_postgresql_the_run_and_its_audit_entry_are_saved_together(
    db: Any,  # noqa: F811 - the fixture of test_runs
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SITE_TIMEZONE", "Asia/Kolkata")
    settings = web.WebSettings(URL, tmp_path, "http://127.0.0.1:1", ORIGIN)
    made = TestClient(web.create_app(settings, sessions=Sessions(MENTOR)))
    made.cookies.set(SESSION_COOKIE, "good")
    run_id = upload(made).json()["id"]
    [(action, objects)] = db.execute(
        "SELECT action, object_ids FROM shared.audit_log"
    ).fetchall()
    assert (action, objects) == ("run.queue", {"run_id": run_id})
    assert made.get(f"/api/runs/{run_id}").json()["status"] == "queued"
    # No audit table: the upload is refused and neither a run nor a file is left behind.
    db.execute("ALTER TABLE shared.audit_log RENAME TO audit_log_away")
    try:
        assert upload(made).status_code == 503
    finally:
        db.execute("ALTER TABLE shared.audit_log_away RENAME TO audit_log")
    assert len(made.get("/api/runs").json()["runs"]) == 1
    assert len(list(tmp_path.iterdir())) == 1
    stray = tmp_path / ("b" * 32 + ".mbz")
    stray.write_bytes(b"x")
    for path in tmp_path.iterdir():
        age(path)
    assert uploads.remove_leftovers(db, tmp_path) == 1
    assert not stray.exists() and len(list(tmp_path.iterdir())) == 1


def age(path: Path) -> Path:
    old = time.time() - 7200
    os.utime(path, (old, old))
    return path


def test_a_failed_commit_leaves_a_file_that_a_later_upload_removes(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def fails_at_commit() -> Iterator[None]:
        saved = list(store.runs)
        yield
        store.runs[:] = saved  # rolled back
        raise psycopg.OperationalError("commit failed")

    working = store.connection.transaction
    monkeypatch.setattr(store.connection, "transaction", fails_at_commit)
    assert upload(client(store, tmp_path)).status_code == 503
    assert store.runs == []
    [leftover] = tmp_path.iterdir()  # kept: the commit might have got through
    monkeypatch.setattr(store.connection, "transaction", working)
    age(leftover)
    assert upload(client(store, tmp_path)).status_code == 202
    [kept] = tmp_path.iterdir()
    assert kept.name == store.runs[0].source.upload


def test_only_old_files_of_our_own_that_no_run_names_are_removed(
    store: Store, tmp_path: Path
) -> None:
    upload(client(store, tmp_path))
    [queued] = tmp_path.iterdir()
    age(queued)
    fresh = tmp_path / ("a" * 32 + ".mbz")
    other = tmp_path / "keep-me.mbz"
    fresh.write_bytes(b"x")
    other.write_bytes(b"x")
    age(other)
    assert uploads.remove_leftovers(store.connection, tmp_path) == 0  # type: ignore[arg-type]
    age(fresh)
    assert uploads.remove_leftovers(store.connection, tmp_path) == 1  # type: ignore[arg-type]
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [queued.name, other.name]
    )


def test_a_chunked_upload_is_refused_before_its_body_is_stored(
    store: Store, tmp_path: Path
) -> None:
    headers = {**GOOD, "Transfer-Encoding": "chunked"}
    answer = upload(client(store, tmp_path), headers=headers)
    assert (answer.status_code, answer.json()["error"]) == (411, "length_required")
    assert not store.runs and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("content_type", "body"),
    [
        ("multipart/form-data", b"no boundary"),
        ("multipart/form-data; boundary=x", b"not a multipart body"),
        (
            "multipart/form-data; boundary=x",
            b"".join(
                b'--x\r\nContent-Disposition: form-data; name="backup"; filename="%d.mbz"'
                b"\r\n\r\nx\r\n" % number
                for number in (1, 2)
            )
            + b"--x--\r\n",
        ),
    ],
    ids=["no-boundary", "broken", "two-files"],
)
def test_a_form_that_cannot_be_read_gets_our_answer(
    store: Store, tmp_path: Path, content_type: str, body: bytes
) -> None:
    headers = {**GOOD, "Content-Type": content_type}
    answer = client(store, tmp_path).post("/api/runs", content=body, headers=headers)
    assert answer.status_code == 400, answer.text
    assert answer.json()["error"] in ("upload_unreadable", "upload_missing")
    assert answer.json()["message"]
    assert not store.runs and not list(tmp_path.iterdir())


def test_the_built_page_is_served_with_security_headers(
    store: Store, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text("<p>page</p>", encoding="utf-8")
    settings = web.WebSettings(
        "unused", tmp_path, "http://gateway.test", ORIGIN, static_dir=tmp_path
    )
    app = web.create_app(settings, sessions=Sessions(MENTOR), connect=store.connect)
    client = TestClient(app, base_url=ORIGIN)
    bare = client.get("/app", follow_redirects=False)
    assert (bare.status_code, bare.headers["location"]) == (308, "app/")
    page = client.get("/app/")
    assert page.text == "<p>page</p>"
    assert "script-src 'self'" in page.headers["content-security-policy"]


def test_without_a_page_folder_there_is_no_page(store: Store, tmp_path: Path) -> None:
    settings = web.WebSettings("unused", tmp_path, "http://gateway.test", ORIGIN)
    app = web.create_app(settings, sessions=Sessions(MENTOR), connect=store.connect)
    assert TestClient(app).get("/app/").status_code == 404

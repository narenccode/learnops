"""The Grading application role on PostgreSQL 16 (design §5.3 "Roles"; the guide on #112, 20 Dec 2026).

`modules/grading/db/grading_app_role.sql` is applied as written (only the role's name is made unique,
because roles belong to the whole server), the role gets a random password for the test, and Grading's
own code then runs on a connection of that role: the queue, a fetch, retention, the model call log and
the draft worker's check. Everything the role must never do is tried and refused.

Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and psycopg is installed. Test data only.
"""

from __future__ import annotations

import io
import os
import secrets
import threading
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import pytest
from test_fetch_cli import ENV, FakeMoodle, submission

from grading import messages, retention
from grading.jobs.fetch_job import fetch_course
from gateway_session import Principal
from grading.jobs.queue import JobQueue, JobRequest, QueueSettings
from grading.web.assignment_route import confirm_pair
from grading.web.course_access import CourseAccess, CourseLink
from grading.web.flag_route import Acknowledged, acknowledge_flag
from grading.worker import main as worker_main
from model_interface.call_log import CallRecord
from model_interface.postgres_log import PostgresCallLogger
from model_interface.postgres_spend import PostgresSpendSource
from moodle_ws import MoodleClient, load_site

URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[3]
DB_FOLDER = Path(__file__).resolve().parents[1] / "db"
ROLE = f"grading_app_{secrets.token_hex(4)}"
PASSWORD = secrets.token_hex(16)  # made for this run, never printed

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def _migrations() -> list[Any]:
    from db_migrate.discovery import discover

    found = discover(ROOT)
    return [m for m in found if m.area == "shared"] + [
        m for m in found if m.area == "grading"
    ]


def _sql(name: str) -> str:
    return (DB_FOLDER / name).read_text(encoding="utf-8").replace("grading_app", ROLE)


def _sql_for(role: str, name: str) -> str:
    return (DB_FOLDER / name).read_text(encoding="utf-8").replace("grading_app", role)


def _role_url() -> str:
    parts = urlsplit(URL)
    netloc = f"{ROLE}:{PASSWORD}@{parts.hostname}:{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


CLEAN = (
    "grading.job",
    "grading.worker_heartbeat",
    "grading.submission_check",
    "grading.similarity_flag",
    "grading.similarity_fingerprint",
    "grading.check_run",
    "grading.submission_excerpt",
    "grading.submission_version",
    "grading.marking_table_snapshot",
    "grading.assignment_key",
    "grading.course_assignment",
    "shared.model_calls",
    "shared.audit_log",
)


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    """The owner's connection: it ran the migrations, so it applies the role file."""
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0]:
            pytest.fail("TEST_DATABASE_URL must name an EMPTY throwaway database")
        conn.execute("CREATE SCHEMA shared")  # the migration runner makes it
        for migration in _migrations():
            with conn.transaction():
                conn.execute(migration.up_sql)
        conn.execute(_sql("grading_app_role.sql"))
        conn.execute(
            psycopg.sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                psycopg.sql.Identifier(ROLE), psycopg.sql.Literal(PASSWORD)
            )
        )
        try:
            yield conn
        finally:
            for table in CLEAN:
                conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
            conn.execute(_sql("grading_app_role_undo.sql"))
            for migration in reversed(_migrations()):
                with conn.transaction():
                    conn.execute(migration.down_sql)
            conn.execute("DROP SCHEMA shared")


@pytest.fixture
def db(database: Any) -> Any:
    for table in CLEAN:
        database.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
    return database


@pytest.fixture
def app(db: Any) -> Iterator[Any]:
    """A connection as the application role."""
    assert psycopg is not None
    with psycopg.connect(_role_url(), autocommit=True) as conn:
        yield conn


# --- what the catalogue holds --------------------------------------------------------------------

TABLES = {
    "grading.job": {"SELECT", "INSERT"},
    "grading.worker_heartbeat": {"SELECT", "INSERT"},
    "grading.assignment_key": {"SELECT", "INSERT"},
    "grading.course_assignment": {"SELECT", "INSERT", "DELETE"},
    "grading.marking_table_snapshot": {"SELECT", "INSERT"},
    "grading.submission_version": {"SELECT", "INSERT"},
    "grading.check_run": {"SELECT", "INSERT"},
    "grading.draft_set": {"SELECT", "INSERT"},
    "grading.draft": {"SELECT", "INSERT"},
    "grading.submission_excerpt": {"SELECT", "INSERT", "DELETE"},
    "grading.submission_check": {"SELECT", "INSERT", "DELETE"},
    "grading.similarity_fingerprint": {"SELECT", "INSERT", "DELETE"},
    "grading.similarity_flag": {"SELECT", "INSERT", "DELETE"},
    "grading.approval": {"SELECT", "INSERT"},
    "grading.write_attempt": {"SELECT", "INSERT"},
    "shared.course_link": {"SELECT"},
    "shared.audit_log": {"INSERT"},
    "shared.model_calls": {"INSERT"},
}
COLUMNS = {
    ("grading.similarity_flag", "UPDATE"): {"acknowledged_by", "acknowledged_at"},
    ("grading.job", "UPDATE"): {
        "status",
        "attempts",
        "lease_owner",
        "lease_expires_at",
        "started_at",
        "finished_at",
        "run_after",
        "error_code",
        "payload",
        "requested_by",
    },  # fmt: skip
    ("grading.worker_heartbeat", "UPDATE"): {"last_seen"},
    ("grading.course_assignment", "UPDATE"): {
        "name",
        "status",
        "max_grade",
        "criteria",
        "seen_at",
    },
    ("grading.submission_version", "UPDATE"): {"state"},
    ("grading.draft_set", "UPDATE"): {"status", "reason_code"},
    ("grading.write_attempt", "UPDATE"): {"status", "error_code", "finished_at"},
    ("shared.model_calls", "SELECT"): {"id"},
}


def test_the_catalogue_holds_exactly_the_reviewed_privileges(db: Any) -> None:
    tables: dict[str, set[str]] = {}
    for name, privilege in db.execute(
        "SELECT c.oid::regclass::text, a.privilege_type FROM pg_class c "
        "CROSS JOIN LATERAL aclexplode(c.relacl) a "
        "WHERE a.grantee = %s::regrole AND c.relnamespace::regnamespace::text IN ('grading', 'shared')",
        (ROLE,),
    ).fetchall():
        tables.setdefault(name, set()).add(privilege)
    assert tables == TABLES
    columns: dict[tuple[str, str], set[str]] = {}
    for name, column, privilege in db.execute(
        "SELECT c.oid::regclass::text, t.attname, a.privilege_type FROM pg_attribute t "
        "JOIN pg_class c ON c.oid = t.attrelid CROSS JOIN LATERAL aclexplode(t.attacl) a "
        "WHERE a.grantee = %s::regrole",
        (ROLE,),
    ).fetchall():
        columns.setdefault((name, privilege), set()).add(column)
    assert columns == COLUMNS
    schemas = db.execute(
        "SELECT n.nspname, a.privilege_type FROM pg_namespace n "
        "CROSS JOIN LATERAL aclexplode(n.nspacl) a WHERE a.grantee = %s::regrole "
        "ORDER BY 1",
        (ROLE,),
    ).fetchall()
    assert schemas == [("grading", "USAGE"), ("shared", "USAGE")]
    # Two functions only: the hosted spend sum and the count of unknown-cost attempts. PUBLIC has no EXECUTE
    # on either (the migration revoked it).
    functions = db.execute(
        "SELECT p.oid::regprocedure::text, a.privilege_type FROM pg_proc p "
        "CROSS JOIN LATERAL aclexplode(p.proacl) a WHERE a.grantee = %s::regrole "
        "AND p.pronamespace::regnamespace::text IN ('grading', 'shared') ORDER BY 1",
        (ROLE,),
    ).fetchall()
    assert functions == [
        ("shared.hosted_spend_usd()", "EXECUTE"),
        ("shared.hosted_unreconciled_attempts()", "EXECUTE"),
    ]
    public = db.execute(
        "SELECT count(*) FROM pg_proc p CROSS JOIN LATERAL aclexplode(p.proacl) a "
        "WHERE p.oid IN ('shared.hosted_spend_usd()'::regprocedure, "
        "'shared.hosted_unreconciled_attempts()'::regprocedure) AND a.grantee = 0"
    ).fetchone()
    assert public == (0,)
    attributes = db.execute(
        "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
        "FROM pg_roles WHERE rolname = %s",
        (ROLE,),
    ).fetchone()
    assert attributes == (True, False, False, False, False, False)


def test_running_the_file_again_changes_nothing(db: Any) -> None:
    db.execute(_sql("grading_app_role.sql"))
    test_the_catalogue_holds_exactly_the_reviewed_privileges(db)


# --- a role that already exists (vnaags' review of #517) -----------------------------------------

ATTRIBUTES = (
    "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, "
    "rolinherit, rolconnlimit FROM pg_roles WHERE rolname = %s"
)


def _grant_count(db: Any, role: str) -> int:
    (count,) = db.execute(
        "SELECT count(DISTINCT c.oid) FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) a "
        "WHERE a.grantee = %s::regrole",
        (role,),
    ).fetchone()
    return int(count)


def _run_and_expect_refusal(role: str) -> str:
    """Runs the file on its own connection: a refusal leaves that session's transaction aborted."""
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.RaiseException) as refused:
            conn.execute(_sql_for(role, "grading_app_role.sql"))
    return str(refused.value)


def test_an_existing_role_with_more_attributes_is_set_back(db: Any) -> None:
    other = f"{ROLE}_wide"
    db.execute(
        f'CREATE ROLE "{other}" NOLOGIN SUPERUSER CREATEDB CREATEROLE REPLICATION '  # noqa: S608
        "BYPASSRLS NOINHERIT CONNECTION LIMIT 1"
    )
    try:
        db.execute(_sql_for(other, "grading_app_role.sql"))
        attributes = db.execute(ATTRIBUTES, (other,)).fetchone()
        assert attributes == (True, False, False, False, False, False, True, -1)
        assert _grant_count(db, other) == len(TABLES)
    finally:
        db.execute(_sql_for(other, "grading_app_role_undo.sql"))


def test_an_existing_role_that_is_a_member_of_another_stops_the_file(db: Any) -> None:
    other, group = f"{ROLE}_member", f"{ROLE}_group"
    db.execute(f'CREATE ROLE "{group}"')  # noqa: S608 - our own names
    db.execute(f'CREATE ROLE "{other}" NOLOGIN CREATEDB IN ROLE "{group}"')  # noqa: S608
    try:
        message = _run_and_expect_refusal(other)
        assert "member of another role" in message and "Nothing was changed" in message
        # The whole file is one transaction: no attribute and no grant changed.
        attributes = db.execute(ATTRIBUTES, (other,)).fetchone()
        assert attributes[:3] == (False, False, True)
        assert _grant_count(db, other) == 0
    finally:
        db.execute(f'DROP ROLE "{other}"')  # noqa: S608
        db.execute(f'DROP ROLE "{group}"')  # noqa: S608


def test_an_existing_role_with_a_member_stops_the_file(db: Any) -> None:
    other, member = f"{ROLE}_has_member", f"{ROLE}_member_user"
    db.execute(f'CREATE ROLE "{other}" NOLOGIN CREATEDB')  # noqa: S608 - our own name
    db.execute(f'CREATE ROLE "{member}"')  # noqa: S608 - our own name
    db.execute(f'GRANT "{other}" TO "{member}"')  # noqa: S608 - our own names
    try:
        message = _run_and_expect_refusal(other)
        assert (
            "another role is a member" in message and "Nothing was changed" in message
        )
        # Membership means the member could inherit or set this role's application grants.
        attributes = db.execute(ATTRIBUTES, (other,)).fetchone()
        assert attributes[:3] == (False, False, True)
        assert _grant_count(db, other) == 0
    finally:
        db.execute(f'REVOKE "{other}" FROM "{member}"')  # noqa: S608 - our own names
        db.execute(f'DROP ROLE "{member}"')  # noqa: S608 - our own name
        db.execute(f'DROP ROLE "{other}"')  # noqa: S608 - our own name


def test_an_existing_role_that_owns_a_table_stops_the_file(db: Any) -> None:
    other = f"{ROLE}_owner"
    db.execute(f'CREATE ROLE "{other}"')  # noqa: S608 - our own name
    db.execute("CREATE TABLE public.owned_by_the_role (id int)")
    db.execute(f'ALTER TABLE public.owned_by_the_role OWNER TO "{other}"')  # noqa: S608
    try:
        message = _run_and_expect_refusal(other)
        assert "owns a table" in message and "REASSIGN OWNED" in message
        assert _grant_count(db, other) == 0
    finally:
        db.execute("DROP TABLE public.owned_by_the_role")
        db.execute(f'DROP ROLE "{other}"')  # noqa: S608


def test_an_existing_role_that_owns_a_database_stops_the_file(db: Any) -> None:
    other, owned = f"{ROLE}_db_owner", f"{ROLE}_owned_db"
    db.execute(f'CREATE ROLE "{other}"')  # noqa: S608 - our own name
    db.execute(f'CREATE DATABASE "{owned}" OWNER "{other}"')  # noqa: S608 - our own names
    try:
        message = _run_and_expect_refusal(other)
        assert "or a database or tablespace" in message and "REASSIGN OWNED" in message
        assert _grant_count(db, other) == 0
    finally:
        db.execute(f'DROP DATABASE "{owned}"')  # noqa: S608 - our own name
        db.execute(f'DROP ROLE "{other}"')  # noqa: S608 - our own name


# --- Grading's code works as the role ------------------------------------------------------------


def test_the_queue_works_as_the_role(app: Any) -> None:
    queue = JobQueue(app, QueueSettings())
    request = JobRequest(
        uuid.uuid4(), "fetch", "moodle53", 6, f"fetch:moodle53:6:all:{uuid.uuid4()}"
    )
    queue.enqueue(request)
    queue.heartbeat("w1", "host")
    queue.heartbeat(
        "w1", "host"
    )  # the second is the ON CONFLICT ... DO UPDATE of last_seen
    claim = queue.claim(
        "w1", ["fetch"]
    )  # FOR UPDATE SKIP LOCKED needs the UPDATE grant
    assert claim is not None
    assert queue.extend_lease(claim)
    assert queue.fail(claim, "moodle_unreachable", retry_after_s=0)
    again = queue.claim("w1", ["fetch"])
    assert again is not None and queue.finish(again)
    assert app.execute("SELECT status FROM grading.job").fetchone() == ("done",)


def test_a_fetch_stores_and_marks_a_resubmission_stale_as_the_role(
    db: Any, app: Any
) -> None:
    db.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES ('moodle53', 6, 84, 'week-2-project', 'mentor-sub-1')"
    )
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle())
    assert fetch_course(client, app, "moodle53", 6).stored == 1
    newer = submission(21) | {"attemptnumber": 1, "timemodified": 1795700000}
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle(rows=[newer]))
    assert fetch_course(client, app, "moodle53", 6).stored == 1
    states = db.execute(
        "SELECT version_key, state FROM grading.submission_version ORDER BY version_key"
    ).fetchall()
    assert states == [("0:1795610928", "stale"), ("1:1795700000", "fetched")]


def test_a_fetch_saves_the_list_and_a_mentor_confirms_as_the_role(
    db: Any, app: Any
) -> None:
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle())
    assert fetch_course(client, app, "moodle53", 6).not_confirmed == 1
    (cmid,) = db.execute("SELECT cmid FROM grading.course_assignment").fetchone()
    mentor = Principal(
        "https://moodle.test", "mentor-sub-1", "mentor", "6", "Demo course"
    )
    access = CourseAccess(mentor, CourseLink("moodle53", 6, "DEMO"))
    with app.transaction():
        assert confirm_pair(app, access, cmid, "week-2-project") == "confirmed"
    assert fetch_course(client, app, "moodle53", 6).stored == 1


def test_a_mentor_acknowledges_a_flag_as_the_role(db: Any, app: Any) -> None:
    client = MoodleClient(load_site("moodle53", ENV), FakeMoodle())
    db.execute(
        "INSERT INTO grading.assignment_key (site_id, moodle_course_id, cmid, b1_idnumber, "
        "confirmed_by) VALUES ('moodle53', 6, 84, 'week-2-project', 'mentor-sub-1')"
    )
    fetch_course(client, app, "moodle53", 6)
    (one,) = db.execute("SELECT id FROM grading.submission_version").fetchone()
    other = db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id, state) "
        "SELECT site_id, moodle_course_id, assignment_idnumber, 22, '0:1', moodle_snapshot, "
        "marking_table_snapshot_id, 'fetched' FROM grading.submission_version WHERE id = %s "
        "RETURNING id",
        (one,),
    ).fetchone()[0]
    a, b = sorted((one, other))
    flag_id = db.execute(
        "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, kind, "
        "method_version) VALUES (%s, %s, 0.7, 0.4, 'report', 'k7w4') RETURNING id",
        (a, b),
    ).fetchone()[0]
    mentor = Principal(
        "https://moodle.test", "mentor-sub-1", "mentor", "6", "Demo course"
    )
    access = CourseAccess(mentor, CourseLink("moodle53", 6, "DEMO"))
    with app.transaction():
        assert isinstance(acknowledge_flag(app, access, flag_id), Acknowledged)


def test_retention_deletes_and_empties_as_the_role(db: Any, app: Any) -> None:
    test_a_fetch_stores_and_marks_a_resubmission_stale_as_the_role(db, app)
    db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, payload, status, "
        "max_attempts, idempotency_key, finished_at) VALUES (gen_random_uuid(), 'fetch', 'moodle53', "
        "6, '{\"x\": 1}', 'done', 5, %s, now())",
        (f"fetch:moodle53:6:all:{uuid.uuid4()}",),
    )
    now = db.execute("SELECT now()").fetchone()[0]
    later = retention.Cutoff(now + timedelta(days=400), now + timedelta(days=1))
    deleted = retention.delete_due(
        app, later
    )  # it empties the ended jobs' payloads too
    assert deleted["submission_excerpt"] >= 1 and deleted["job"] == 1
    assert db.execute("SELECT count(*) FROM grading.submission_excerpt").fetchone() == (
        0,
    )
    assert db.execute("SELECT count(*) FROM grading.submission_check").fetchone() == (
        0,
    )
    # The ended job is emptied; the draft jobs the fetch queued are still active and keep theirs.
    assert db.execute(
        "SELECT payload FROM grading.job WHERE status = 'done'"
    ).fetchone() == ({},)
    assert (
        db.execute(
            "SELECT count(*) FROM shared.audit_log WHERE action = 'retention.deleted'"
        ).fetchone()[0]
        >= 1
    )


def test_the_model_call_log_is_written_and_only_its_id_comes_back(app: Any) -> None:
    meta = {
        "provider": "local", "model": "m", "input_tokens": 12, "output_tokens": 3,
        "latency_ms": 40, "cost_estimate": 0.0, "prompt_version": "v1",
    }  # fmt: skip
    call_id = PostgresCallLogger(app).record(CallRecord("grade_draft", 1, "ok", meta))
    assert isinstance(call_id, uuid.UUID)


def run_draft_check(url: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stop = threading.Event()
    stop.set()
    env = {"GRADING_DATABASE_URL": url, "MODEL_PROVIDER": "local"}
    code = worker_main(["draft", "--check"], environ=env, out=out, err=err, stop=stop)
    return code, out.getvalue(), err.getvalue()


def test_the_draft_check_asks_for_the_insert_grant_without_reading_the_log(
    db: Any,
) -> None:
    code, out, _ = run_draft_check(_role_url())
    assert code == 0 and "No model was called" in out
    db.execute(f'REVOKE INSERT ON shared.model_calls FROM "{ROLE}"')  # noqa: S608 - our own name
    try:
        code, _, err = run_draft_check(_role_url())
        assert code == 1 and err.strip() == messages.WORKER_CHECK_NO_MODEL_LOG
        assert PASSWORD not in err
    finally:
        db.execute(f'GRANT INSERT ON shared.model_calls TO "{ROLE}"')  # noqa: S608


def run_hosted_draft_check(url: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stop = threading.Event()
    stop.set()
    env = {"GRADING_DATABASE_URL": url, "MODEL_PROVIDER": "hosted"}
    code = worker_main(["draft", "--check"], environ=env, out=out, err=err, stop=stop)
    return code, out.getvalue(), err.getvalue()


def test_the_hosted_draft_check_asks_for_the_spend_function_and_the_role_can_read_the_sum(
    db: Any, app: Any
) -> None:
    code, out, _ = run_hosted_draft_check(_role_url())
    assert code == 0 and "No model was called" in out
    # As the real role: the sum comes back, the costs themselves stay unreadable.
    assert PostgresSpendSource(app).hosted_spend_usd() == 0.0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):  # type: ignore[union-attr]
        app.execute("SELECT cost_estimate FROM shared.model_calls")
    db.execute(f'REVOKE EXECUTE ON FUNCTION shared.hosted_spend_usd() FROM "{ROLE}"')  # noqa: S608
    try:
        code, _, err = run_hosted_draft_check(_role_url())
        assert code == 1 and err.strip() == messages.WORKER_CHECK_NO_SPEND
        assert PASSWORD not in err
        # The local provider never reads the spend, so its check does not ask for the grant.
        assert run_draft_check(_role_url())[0] == 0
    finally:
        db.execute(f'GRANT EXECUTE ON FUNCTION shared.hosted_spend_usd() TO "{ROLE}"')  # noqa: S608


@pytest.mark.parametrize(
    "function",
    ["shared.hosted_spend_usd()", "shared.hosted_unreconciled_attempts()"],
    ids=["the sum", "the unknown-cost count"],
)
def test_the_hosted_draft_check_fails_when_either_spend_function_is_not_granted(
    db: Any, app: Any, function: str
) -> None:
    """Review of #609: the source calls both, so a role missing either must fail the preflight."""
    db.execute(f'REVOKE EXECUTE ON FUNCTION {function} FROM "{ROLE}"')  # noqa: S608
    try:
        code, _, err = run_hosted_draft_check(_role_url())
        assert code == 1 and err.strip() == messages.WORKER_CHECK_NO_SPEND
        assert "shared.hosted_spend_usd()" in err
        assert (
            "shared.hosted_unreconciled_attempts()" in err
        )  # the message names both grants
        assert PASSWORD not in err
        assert (
            run_draft_check(_role_url())[0] == 0
        )  # the local provider never asks for them
    finally:
        db.execute(f'GRANT EXECUTE ON FUNCTION {function} TO "{ROLE}"')  # noqa: S608
    assert run_hosted_draft_check(_role_url())[0] == 0  # the cleanup restored it


# --- what the role is refused --------------------------------------------------------------------

REFUSED = [
    "TRUNCATE grading.job",
    "DELETE FROM grading.job WHERE false",
    "UPDATE grading.job SET type = type WHERE false",
    "UPDATE grading.job SET idempotency_key = idempotency_key WHERE false",
    "UPDATE grading.approval SET id = id WHERE false",
    "DELETE FROM grading.approval WHERE false",
    "DELETE FROM grading.assignment_key WHERE false",
    "UPDATE grading.course_assignment SET cmid = cmid WHERE false",
    "UPDATE grading.course_assignment SET site_id = site_id WHERE false",
    "UPDATE grading.assignment_key SET cmid = cmid WHERE false",
    "SELECT id FROM grading.assignment_key FOR UPDATE",
    "UPDATE grading.submission_version SET learner_ref = learner_ref WHERE false",
    "DELETE FROM grading.submission_version WHERE false",
    "UPDATE grading.draft SET status = status WHERE false",
    "UPDATE grading.draft_set SET prompt_version = prompt_version WHERE false",
    "UPDATE grading.draft_set SET version_id = version_id WHERE false",
    "DELETE FROM grading.draft_set WHERE false",
    "UPDATE grading.similarity_fingerprint SET kind = kind WHERE false",
    "UPDATE grading.similarity_flag SET score = score WHERE false",
    "UPDATE grading.similarity_flag SET version_a = version_a WHERE false",
    "UPDATE grading.write_attempt SET intended = intended WHERE false",
    "DELETE FROM grading.write_attempt WHERE false",
    "SELECT task FROM shared.model_calls",
    "UPDATE shared.model_calls SET outcome = outcome WHERE false",
    "SELECT * FROM shared.audit_log",
    "DELETE FROM shared.audit_log WHERE false",
    "INSERT INTO shared.course_link SELECT * FROM shared.course_link WHERE false",
    "UPDATE shared.course_link SET id = id WHERE false",
    "CREATE TABLE grading.extra (id int)",
    "CREATE TABLE shared.extra (id int)",
    "ALTER TABLE grading.approval DISABLE TRIGGER ALL",
    "CREATE ROLE extra_role",
]


@pytest.mark.parametrize("statement", REFUSED)
def test_the_role_is_refused(app: Any, statement: str) -> None:
    assert psycopg is not None
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(statement)


def test_the_updates_it_needs_are_allowed_column_by_column(app: Any) -> None:
    for statement in (
        "UPDATE grading.job SET status = status, payload = payload WHERE false",
        "UPDATE grading.submission_version SET state = state WHERE false",
        "UPDATE grading.write_attempt SET status = status, error_code = error_code WHERE false",
        "SELECT id FROM grading.submission_version FOR UPDATE",
        "UPDATE grading.draft_set SET status = status, reason_code = reason_code WHERE false",
        "DELETE FROM grading.submission_check WHERE false",
        "DELETE FROM grading.similarity_fingerprint WHERE false",
        "INSERT INTO grading.assignment_key SELECT * FROM grading.assignment_key WHERE false",
        "DELETE FROM grading.course_assignment WHERE false",
        "UPDATE grading.course_assignment SET name = name, seen_at = seen_at WHERE false",
        "DELETE FROM grading.similarity_flag WHERE false",
        "UPDATE grading.similarity_flag SET acknowledged_by = acknowledged_by, "
        "acknowledged_at = acknowledged_at WHERE false",
    ):
        app.execute(statement)


def test_a_mentor_reads_the_matched_lines_as_the_role(db: Any, app: Any) -> None:
    from grading.web.matches_route import Matched, PostgresMatches

    ids = []
    for learner in (31, 32):
        table = db.execute(
            "INSERT INTO grading.marking_table_snapshot (site_id, moodle_course_id, "
            "assignment_idnumber, table_hash, parsed) VALUES ('moodle53', 6, 'week-2-project', "
            "%s, '{}'::jsonb) RETURNING id",
            (f"{learner:064d}",),
        ).fetchone()[0]
        ids.append(
            db.execute(
                "INSERT INTO grading.submission_version (site_id, moodle_course_id, "
                "assignment_idnumber, learner_ref, version_key, moodle_snapshot, "
                "marking_table_snapshot_id, state) VALUES ('moodle53', 6, 'week-2-project', %s, "
                "'0:1', '{}'::jsonb, %s, 'fetched') RETURNING id",
                (learner, table),
            ).fetchone()[0]
        )
    a, b = sorted(ids)
    for version_id, path in ((a, "src/a.py"), (b, "lib/b.py")):
        db.execute(
            "INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, "
            "fingerprint, status) VALUES (%s, 'code', 'k7w4', %s::jsonb, 'ok')",
            (version_id, '{"hashes": [[1, "%s", 3], [2, "%s", 4]]}' % (path, path)),
        )
    flag_id = db.execute(
        "INSERT INTO grading.similarity_flag (version_a, version_b, score, threshold, kind, "
        "method_version) VALUES (%s, %s, 0.9, 0.5, 'code', 'k7w4') RETURNING id",
        (a, b),
    ).fetchone()[0]
    mentor = Principal(
        "https://moodle.test", "mentor-sub-1", "mentor", "6", "Demo course"
    )
    access = CourseAccess(mentor, CourseLink("moodle53", 6, "DEMO"))
    found = PostgresMatches(_role_url(), 5.0).matches(access, flag_id)
    assert isinstance(found, Matched) and found.sides is not None
    assert [side.files for side in found.sides] == [
        (("src/a.py", ((3, 4),)),),
        (("lib/b.py", ((3, 4),)),),
    ]

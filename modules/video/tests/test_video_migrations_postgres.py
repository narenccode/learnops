"""Live checks of the Video migrations on PostgreSQL 16 (PRD C4.5, OPS-07).

Skipped unless TEST_DATABASE_URL names a throwaway database and psycopg is installed. They refuse
to run on a database that is not empty, because they create and drop the `video` schema. The SQL
files are run directly, in the order `libs/db_migrate` would run them (decision 0024); the runner
itself is not imported, because it is not on `main` yet (PR #303).
"""

import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_video_migrations_static import COLUMNS, STATE_LISTS, WIDENED

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
URL = os.environ.get("TEST_DATABASE_URL", "")
VECTORS = (
    Path(__file__).resolve().parents[3]
    / "contracts"
    / "test-vectors"
    / "relative-path.v1.json"
)

pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
psycopg = pytest.importorskip("psycopg") if URL else None


def _scripts(direction: str) -> list[Path]:
    scripts = sorted(MIGRATIONS.glob(f"*.{direction}.sql"))
    return scripts if direction == "up" else scripts[::-1]


def _run(conn: Any, direction: str) -> None:
    for path in _scripts(direction):
        # One transaction per migration, as the runner does.
        with conn.transaction():
            conn.execute(path.read_text(encoding="utf-8"))


def _video_schema_exists(conn: Any) -> bool:
    row = conn.execute(
        "SELECT count(*) FROM pg_namespace WHERE nspname = 'video'"
    ).fetchone()
    return bool(row[0])


@pytest.fixture(scope="module")
def conn() -> Iterator[Any]:
    assert psycopg is not None
    with psycopg.connect(URL, autocommit=True) as connection:
        tables = connection.execute(
            "SELECT count(*) FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchone()
        if tables[0] or _video_schema_exists(connection):
            pytest.fail(
                "TEST_DATABASE_URL must name an EMPTY throwaway database; refusing to run"
            )
        _run(connection, "up")
        yield connection
        if _video_schema_exists(connection):
            _run(connection, "down")


def _lesson(conn: Any, **overrides: Any) -> uuid.UUID:
    values: dict[str, Any] = {
        "course_slug": "python-basics",
        "lesson_id": f"01-intro/{uuid.uuid4().hex[:8]}-welcome",
        "lti_context_id": "42",
        "iss": "https://moodle.example.test",
        "title": "Welcome",
        "kind": "upload",
        "state": "uploading",
        "created_by_sub": "mentor-1",
    } | overrides
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO video.lesson ({columns}) VALUES ({marks}) RETURNING id",
        list(values.values()),
    ).fetchone()
    return row[0]  # type: ignore[no-any-return]


def _insert(conn: Any, table: str, values: dict[str, Any]) -> uuid.UUID:
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO video.{table} ({columns}) VALUES ({marks}) RETURNING id",
        list(values.values()),
    ).fetchone()
    return row[0]  # type: ignore[no-any-return]


def _upload(lesson_id: uuid.UUID, **overrides: Any) -> dict[str, Any]:
    return {
        "lesson_id": lesson_id,
        "tus_id": uuid.uuid4().hex,
        "role": "main",
        "size_bytes": 700_000_000,
        "offset_bytes": 0,
        "storage_key": "raw/upload-1.mp4",
        "state": "in_progress",
        "iss": "https://moodle.example.test",
        "lti_context_id": "42",
        "uploaded_by_sub": "mentor-1",
    } | overrides


def _job(lesson_id: uuid.UUID | None, **overrides: Any) -> dict[str, Any]:
    return {
        "lesson_id": lesson_id,
        "kind": "process",
        "state": "queued",
        "pipeline_version": "1.0.0",
        "max_attempts": 3,
    } | overrides


def _checkpoint(lesson_id: uuid.UUID, **overrides: Any) -> dict[str, Any]:
    return {
        "lesson_id": lesson_id,
        "revision": 1,
        "chapter_number": 1,
        "chapter_start": 0.0,
        "chapter_end": 120.5,
        "title": "Variables",
        "idnumber": "cp-01-02-r1-01",
        "questions": "[]",
    } | overrides


def test_server_is_postgresql_16(conn: Any) -> None:
    version = conn.execute("SHOW server_version_num").fetchone()[0]
    assert int(version) // 10000 == 16, version


def test_up_creates_the_tables_with_the_design_columns(conn: Any) -> None:
    rows = conn.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'video'"
    ).fetchall()
    found: dict[str, set[str]] = {}
    for table, column in rows:
        found.setdefault(table, set()).add(column)
    assert found == COLUMNS


def test_times_are_timestamptz_and_ids_are_uuid(conn: Any) -> None:
    rows = conn.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'video'"
    ).fetchall()
    for table, column, data_type in rows:
        if column.endswith("_at") or column == "run_after":
            assert data_type == "timestamp with time zone", (table, column)
        if (
            column == "id"
            or column in {"job_id"}
            or (column == "lesson_id" and table != "lesson")
        ):
            assert data_type == "uuid", (table, column)


def test_defaults_fill_ids_times_and_review_state(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        row = conn.execute(
            "SELECT created_at IS NOT NULL, review_state FROM video.lesson WHERE id = %s",
            [lesson],
        ).fetchone()
        assert row == (True, "draft")
        job = _insert(conn, "job", _job(lesson))
        row = conn.execute(
            "SELECT attempts, run_after IS NOT NULL FROM video.job WHERE id = %s", [job]
        ).fetchone()
        assert row == (0, True)


@pytest.mark.parametrize(("table", "column"), sorted(STATE_LISTS))
def test_every_state_outside_the_design_list_is_refused(
    conn: Any, table: str, column: str
) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        job = _insert(conn, "job", _job(lesson))
        bad = {column: "not-a-state"}
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            if table == "lesson":
                _lesson(conn, **bad)
            elif table == "upload":
                _insert(conn, "upload", _upload(lesson, **bad))
            elif table == "job":
                _insert(conn, "job", _job(lesson, **bad))
            elif table == "checkpoint":
                _insert(conn, "checkpoint", _checkpoint(lesson, **bad))
            else:
                _insert(
                    conn,
                    "step",
                    {"job_id": job, "name": "validate", "state": "pending"} | bad,
                )


def test_every_state_of_the_design_list_is_accepted(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        for state in STATE_LISTS[("lesson", "state")]:
            _lesson(conn, state=state)
        lesson = _lesson(conn)
        for role in STATE_LISTS[("upload", "role")]:
            _insert(conn, "upload", _upload(lesson, role=role))
        # Migration 0006 widens the job kinds and step names with `checkpoints`.
        for kind in (STATE_LISTS[("job", "kind")] | {WIDENED}) - {"bbb_poll"}:
            _insert(conn, "job", _job(lesson, kind=kind))
        job = _insert(conn, "job", _job(lesson))
        for name in STATE_LISTS[("step", "name")] | {WIDENED}:
            _insert(conn, "step", {"job_id": job, "name": name, "state": "pending"})
        for number, state in enumerate(STATE_LISTS[("checkpoint", "state")], start=1):
            values = _checkpoint(lesson, chapter_number=number, state=state)
            if state == "approved":
                values |= {"approved_by_sub": "mentor-1", "approved_at": "2026-12-30"}
            _insert(conn, "checkpoint", values)


def test_a_checkpoint_is_unique_per_lesson_revision_and_chapter(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        _insert(conn, "checkpoint", _checkpoint(lesson))
        _insert(conn, "checkpoint", _checkpoint(lesson, chapter_number=2))
        _insert(conn, "checkpoint", _checkpoint(lesson, revision=2))
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            _insert(conn, "checkpoint", _checkpoint(lesson))


def test_a_checkpoint_defaults_to_a_draft_with_an_empty_list(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        values = _checkpoint(lesson)
        values.pop("questions")
        row = conn.execute(
            "INSERT INTO video.checkpoint (lesson_id, revision, chapter_number, chapter_start, "
            "chapter_end, title, idnumber) VALUES (%s, 1, 1, 0, 10, 'T', 'cp-01-01-r1-01') "
            "RETURNING state, questions::text, created_at IS NOT NULL, updated_at IS NOT NULL, "
            "approved_by_sub",
            [lesson],
        ).fetchone()
        assert row == ("draft", "[]", True, True, None)


@pytest.mark.parametrize(
    "bad",
    [
        {"revision": 0},
        {"chapter_number": 0},
        {"chapter_number": 100},  # the idnumber has two digits for the chapter
        {"chapter_start": -1.0},
        {"chapter_end": 0.0},  # not after the start
        {"idnumber": ""},
        {"idnumber": "CP-01-01-r1-01"},
        {"idnumber": "cp_01"},
        {"idnumber": "cp--01"},
        {"questions": '{"not": "a list"}'},
        {"state": "approved"},  # no approver
    ],
)
def test_a_checkpoint_that_breaks_a_rule_is_refused(
    conn: Any, bad: dict[str, Any]
) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _insert(conn, "checkpoint", _checkpoint(lesson, **bad))


def test_a_lesson_with_checkpoints_cannot_be_deleted(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        _insert(conn, "checkpoint", _checkpoint(lesson))
        with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
            conn.execute("DELETE FROM video.lesson WHERE id = %s", [lesson])


def test_course_slug_and_lesson_id_are_unique_together(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        _lesson(conn, lesson_id="01-intro/01-welcome")
        _lesson(conn, lesson_id="01-intro/01-welcome", course_slug="other-course")
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            _lesson(conn, lesson_id="01-intro/01-welcome")


def test_source_ref_is_unique_only_where_set(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        _lesson(conn)
        _lesson(conn)  # two lessons without a recording id
        _lesson(conn, kind="bbb", source_ref="rec-1", created_by_sub=None)
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            _lesson(conn, kind="bbb", source_ref="rec-1", created_by_sub=None)


def test_tus_id_is_unique(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        _insert(conn, "upload", _upload(lesson, tus_id="tus-1"))
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            _insert(conn, "upload", _upload(lesson, tus_id="tus-1"))


def test_one_row_per_step_of_a_job(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        job = _insert(conn, "job", _job(_lesson(conn)))
        _insert(conn, "step", {"job_id": job, "name": "transcode", "state": "pending"})
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            _insert(
                conn, "step", {"job_id": job, "name": "transcode", "state": "pending"}
            )


def test_only_a_bbb_poll_job_has_no_lesson_and_no_pipeline_version(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        _insert(conn, "job", _job(None, kind="bbb_poll", pipeline_version=None))
        for values in (
            _job(None),  # a process job without a lesson
            _job(
                lesson, kind="bbb_poll", pipeline_version=None
            ),  # a poll job with a lesson
            _job(lesson, pipeline_version=None),  # a process job without a version
        ):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                _insert(conn, "job", values)


def test_upload_offset_stays_within_the_size(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        _insert(conn, "upload", _upload(lesson, offset_bytes=700_000_000))
        for bad in (
            {"offset_bytes": 700_000_001},
            {"offset_bytes": -1},
            {"size_bytes": -1},
        ):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                _insert(conn, "upload", _upload(lesson, **bad))


def test_attempt_counts_cannot_be_negative(conn: Any) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        for bad in ({"attempts": -1}, {"max_attempts": 0}):
            with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
                _insert(conn, "job", _job(lesson, **bad))
        job = _insert(conn, "job", _job(lesson))
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _insert(
                conn,
                "step",
                {"job_id": job, "name": "poster", "state": "pending", "attempts": -1},
            )


@pytest.mark.parametrize("child", ["upload", "job"])
def test_a_lesson_with_uploads_or_jobs_cannot_be_deleted(conn: Any, child: str) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn)
        _insert(conn, child, _upload(lesson) if child == "upload" else _job(lesson))
        with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
            conn.execute("DELETE FROM video.lesson WHERE id = %s", [lesson])


@pytest.mark.parametrize(
    "path",
    [
        "01-intro/01-welcome",
        "live-2026a/03-loops",
        "01-intro/notes..txt",
        "notes..txt",
        "raw/..hidden/upload.mp4",
        "raw/upload...mp4",
    ],
)
def test_relative_paths_are_accepted(conn: Any, path: str) -> None:
    with conn.transaction(force_rollback=True):
        lesson = _lesson(conn, lesson_id=path)
        _insert(conn, "upload", _upload(lesson, storage_key=path))


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/srv/learnops-media/raw/upload.mp4",
        "https://media.example.test/raw/upload.mp4",
        "s3://bucket/raw/upload.mp4",
        "raw\\upload.mp4",
        "..",
        "../outside",
        "raw/../../etc",
        "raw/..",
        # Found in the review of #311: each is refused by the B6 relative_path rule.
        "C:/Users/x/a.mp4",
        "file:/srv/a.mp4",
        "data:video/mp4;base64,AAA",
        "raw/a.mp4?token=x",
        "raw/a b.mp4",
        "raw//a",
        "./a",
        "raw/%2e%2e/a",
    ],
)
def test_paths_that_are_not_relative_are_refused(conn: Any, path: str) -> None:
    with conn.transaction(force_rollback=True):
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _lesson(conn, lesson_id=path)
        lesson = _lesson(conn)
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            _insert(conn, "upload", _upload(lesson, storage_key=path))


def test_the_database_rule_agrees_with_the_shared_b6_path_vectors(conn: Any) -> None:
    """contracts/test-vectors/relative-path.v1.json is the shared truth for B6.3 relative paths."""
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    wrong = []
    for group, expected in (("valid", True), ("invalid", False)):
        for case in vectors[group]:
            path = case["path"]
            if chr(0) in path:  # PostgreSQL text cannot hold a NUL at all
                continue
            row = conn.execute("SELECT video.is_relative_path(%s)", [path]).fetchone()
            if row[0] is not expected:
                wrong.append((group, ascii(path)))
    assert wrong == []


def test_indexes_for_resuming_and_claiming_exist(conn: Any) -> None:
    rows = conn.execute(
        "SELECT tablename, indexdef FROM pg_indexes WHERE schemaname = 'video'"
    ).fetchall()
    definitions = {(table, d.split(" USING btree ")[1]) for table, d in rows}
    assert ("upload", "(iss, uploaded_by_sub, lti_context_id)") in definitions
    assert ("job", "(state, run_after)") in definitions


def test_a_job_can_be_claimed_with_skip_locked(conn: Any) -> None:
    """The claim query of design section 3 (Q1) runs against this table shape."""
    with conn.transaction(force_rollback=True):
        job = _insert(conn, "job", _job(_lesson(conn)))
        claimed = conn.execute(
            "SELECT id FROM video.job WHERE state = 'queued' AND run_after <= now() "
            "ORDER BY run_after LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        assert claimed == (job,)


def test_down_with_checkpoint_rows_removes_them_and_narrows_the_checks(
    conn: Any,
) -> None:
    """The down migration of 0006 deletes the `checkpoints` jobs and steps first, so it works on data."""
    lesson = _lesson(conn)
    job = _insert(conn, "job", _job(lesson, kind=WIDENED))
    _insert(conn, "step", {"job_id": job, "name": WIDENED, "state": "pending"})
    other = _insert(conn, "job", _job(lesson))
    _insert(conn, "step", {"job_id": other, "name": WIDENED, "state": "pending"})
    _insert(conn, "checkpoint", _checkpoint(lesson))
    with conn.transaction():
        conn.execute((MIGRATIONS / "0006_checkpoint.down.sql").read_text("utf-8"))
    count = conn.execute(
        "SELECT (SELECT count(*) FROM video.job WHERE kind = 'checkpoints'), "
        "(SELECT count(*) FROM video.step WHERE name = 'checkpoints'), "
        "(SELECT count(*) FROM video.job WHERE id = %s)",
        [other],
    ).fetchone()
    assert count == (0, 0, 1)  # the other job stays, only its checkpoints step goes
    assert not conn.execute("SELECT to_regclass('video.checkpoint')").fetchone()[0]
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        _insert(conn, "job", _job(lesson, kind=WIDENED))
    with conn.transaction():
        conn.execute((MIGRATIONS / "0006_checkpoint.up.sql").read_text("utf-8"))
    _insert(conn, "job", _job(lesson, kind=WIDENED))
    conn.execute("DELETE FROM video.step")
    conn.execute("DELETE FROM video.job")
    conn.execute("DELETE FROM video.lesson")


def test_down_removes_everything_and_up_works_again(conn: Any) -> None:
    """Last test of the file: it leaves the database as it found it."""
    _run(conn, "down")
    assert not _video_schema_exists(conn)
    _run(conn, "up")
    assert _video_schema_exists(conn)
    _run(conn, "down")
    assert not _video_schema_exists(conn)

"""Static checks of the Video migrations (PRD C4.5, OPS-07), with no database.

The expected tables, columns and states are written out from docs/design/video.md section 5
(Q4 and Q17 confirmed), so a migration that drifts from the design fails here. The layout rules
are those of decision 0024 (libs/db_migrate, PR #303).
"""

import re
from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
FILE_NAME = re.compile(r"(?P<version>\d{4})_[a-z0-9_]+\.(?P<direction>up|down)\.sql")

# Design section 5, column for column.
COLUMNS: dict[str, set[str]] = {
    "lesson": {
        "id",
        "course_slug",
        "lesson_id",
        "lti_context_id",
        "iss",
        "title",
        "kind",
        "source_ref",
        "state",
        "duration_s",
        "pipeline_version",
        "created_by_sub",
        "created_at",
        "ready_at",
        "raw_deleted_at",
        "removed_at",
        "review_state",
        "pending_pipeline_version",
        "approved_by_sub",
        "approved_at",
    },
    "upload": {
        "id",
        "lesson_id",
        "tus_id",
        "role",
        "size_bytes",
        "offset_bytes",
        "storage_key",
        "state",
        "iss",
        "lti_context_id",
        "uploaded_by_sub",
        "created_at",
        "completed_at",
        "last_activity_at",
    },
    "job": {
        "id",
        "lesson_id",
        "kind",
        "state",
        "pipeline_version",
        "attempts",
        "max_attempts",
        "run_after",
        "locked_by",
        "locked_at",
        "error_code",
        "error_message",
        "created_by_sub",
        "created_at",
        "finished_at",
    },
    "step": {
        "id",
        "job_id",
        "name",
        "state",
        "attempts",
        "error_code",
        "error_message",
        "started_at",
        "finished_at",
    },
}

# Design section 5: every state list, as (table, column) -> values.
STATE_LISTS: dict[tuple[str, str], set[str]] = {
    ("lesson", "kind"): {"upload", "bbb"},
    ("lesson", "state"): {"uploading", "queued", "processing", "ready", "failed"},
    ("lesson", "review_state"): {"draft", "approved"},
    ("upload", "role"): {"main", "camera", "screen"},
    ("upload", "state"): {"in_progress", "complete", "aborted"},
    ("job", "kind"): {"process", "reprocess", "bbb_intake", "bbb_poll"},
    ("job", "state"): {"queued", "running", "succeeded", "failed"},
    ("step", "name"): {
        "validate",
        "transcode",
        "poster",
        "extract_audio",
        "transcribe",
        "chapters",
        "summary",
        "slides",
        "manifest",
        "publish",
    },
    ("step", "state"): {"pending", "running", "succeeded", "failed", "skipped"},
}

TIME_COLUMNS = {
    (table, column)
    for table, columns in COLUMNS.items()
    for column in columns
    if column.endswith("_at") or column == "run_after"
}


def _files() -> list[Path]:
    return sorted(MIGRATIONS.glob("*.sql"))


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def _all_up_sql() -> str:
    return "\n".join(
        _strip_comments(p.read_text(encoding="utf-8"))
        for p in _files()
        if ".up." in p.name
    )


def _table_bodies() -> dict[str, str]:
    bodies: dict[str, str] = {}
    for match in re.finditer(
        r"CREATE TABLE video\.(\w+)\s*\((.*?)\n\);", _all_up_sql(), re.DOTALL
    ):
        bodies[match[1]] = match[2]
    return bodies


def _column_types(body: str) -> dict[str, str]:
    """One column per line: `name type ...`; constraint lines start with CONSTRAINT."""
    columns: dict[str, str] = {}
    for line in body.splitlines():
        words = line.strip().rstrip(",").split()
        # Constraint lines and their continuation lines are not columns.
        if len(words) < 2 or not re.fullmatch(r"[a-z_]+", words[0]):
            continue
        columns[words[0]] = " ".join(words[1:])
    return columns


def _created(sql: str) -> set[str]:
    sql = _strip_comments(sql)
    found = {f"schema:{s}" for s in re.findall(r"CREATE SCHEMA (\w+)", sql)}
    found |= {f"table:{t}" for t in re.findall(r"CREATE TABLE ([\w.]+)", sql)}
    # An index lives in its table's schema and cannot be qualified in CREATE INDEX.
    found |= {
        f"index:video.{i}" for i in re.findall(r"CREATE (?:UNIQUE )?INDEX (\w+)", sql)
    }
    found |= {f"function:{f}" for f in re.findall(r"CREATE FUNCTION ([\w.]+)", sql)}
    return found


def _dropped(sql: str) -> set[str]:
    sql = _strip_comments(sql)
    found = {f"schema:{s}" for s in re.findall(r"DROP SCHEMA (\w+)", sql)}
    found |= {f"table:{t}" for t in re.findall(r"DROP TABLE ([\w.]+)", sql)}
    found |= {f"index:{i}" for i in re.findall(r"DROP INDEX ([\w.]+)", sql)}
    found |= {f"function:{f}" for f in re.findall(r"DROP FUNCTION ([\w.]+)", sql)}
    return found


def _pairs() -> dict[str, dict[str, Path]]:
    pairs: dict[str, dict[str, Path]] = {}
    for path in _files():
        match = FILE_NAME.fullmatch(path.name)
        assert (
            match is not None
        ), f"{path.name} does not follow NNNN_words.(up|down).sql"
        stem = path.name.rsplit(".", 2)[0]
        pairs.setdefault(stem, {})[match["direction"]] = path
    return pairs


def test_there_are_migrations() -> None:
    assert _files(), f"no migrations in {MIGRATIONS}"


def test_every_file_name_follows_decision_0024() -> None:
    for path in MIGRATIONS.iterdir():
        assert FILE_NAME.fullmatch(path.name) or path.name == "README.md", path.name


def test_every_up_has_a_down_and_every_down_an_up() -> None:
    for stem, directions in _pairs().items():
        assert set(directions) == {
            "up",
            "down",
        }, f"{stem} has only {sorted(directions)}"


def test_numbers_start_at_0001_without_gaps_or_repeats() -> None:
    versions = [int(stem[:4]) for stem in sorted(_pairs())]
    assert versions == list(range(1, len(versions) + 1))


def test_the_first_migration_creates_the_video_schema() -> None:
    first = sorted(_pairs())[0]
    up_sql = _strip_comments(_pairs()[first]["up"].read_text(encoding="utf-8"))
    assert re.search(r"CREATE SCHEMA video\b", up_sql)


@pytest.mark.parametrize("stem", sorted(_pairs()) or ["none"])
def test_each_down_drops_exactly_what_its_up_creates(stem: str) -> None:
    pair = _pairs()[stem]
    created = _created(pair["up"].read_text(encoding="utf-8"))
    dropped = _dropped(pair["down"].read_text(encoding="utf-8"))
    assert created, f"{stem} creates nothing"
    assert dropped == created


def test_down_scripts_never_cascade() -> None:
    for path in _files():
        if ".down." in path.name:
            assert (
                "CASCADE"
                not in _strip_comments(path.read_text(encoding="utf-8")).upper()
            ), path.name


def test_the_four_tables_of_c4_5_exist() -> None:
    assert set(_table_bodies()) == set(COLUMNS)


@pytest.mark.parametrize("table", sorted(COLUMNS))
def test_every_column_of_the_design_is_present_and_no_other(table: str) -> None:
    assert set(_column_types(_table_bodies()[table])) == COLUMNS[table]


@pytest.mark.parametrize("table", sorted(COLUMNS))
def test_primary_key_is_a_generated_uuid(table: str) -> None:
    id_type = _column_types(_table_bodies()[table])["id"]
    assert (
        id_type.startswith("uuid")
        and "PRIMARY KEY" in id_type
        and "gen_random_uuid()" in id_type
    )


@pytest.mark.parametrize(("table", "column"), sorted(TIME_COLUMNS))
def test_every_time_is_timestamptz(table: str, column: str) -> None:
    assert _column_types(_table_bodies()[table])[column].startswith("timestamptz")


@pytest.mark.parametrize(("table", "column"), sorted(STATE_LISTS))
def test_every_state_list_is_a_check_with_exactly_the_design_values(
    table: str, column: str
) -> None:
    lists = re.findall(rf"CHECK \({column} IN \(([^)]*)\)\)", _table_bodies()[table])
    assert len(lists) == 1, f"{table}.{column}: expected one CHECK ... IN (...)"
    values = {v.strip().strip("'") for v in lists[0].split(",")}
    assert values == STATE_LISTS[(table, column)]


def test_required_unique_constraints() -> None:
    bodies = {t: re.sub(r"\s+", " ", b) for t, b in _table_bodies().items()}
    assert "UNIQUE (course_slug, lesson_id)" in bodies["lesson"]
    assert "UNIQUE (source_ref)" in bodies["lesson"]
    assert "UNIQUE (tus_id)" in bodies["upload"]
    assert "UNIQUE (job_id, name)" in bodies["step"]


def test_required_indexes() -> None:
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert re.search(
        r"CREATE INDEX \w+ ON video\.upload \(iss, uploaded_by_sub, lti_context_id\)",
        sql,
    )
    assert re.search(r"CREATE INDEX \w+ ON video\.job \(state, run_after\)", sql)
    assert re.search(r"CREATE INDEX \w+ ON video\.upload \(lesson_id\)", sql)
    assert re.search(r"CREATE INDEX \w+ ON video\.job \(lesson_id\)", sql)


def test_job_lesson_and_pipeline_version_rules() -> None:
    body = re.sub(r"\s+", " ", _table_bodies()["job"])
    assert "CHECK ((kind = 'bbb_poll') = (lesson_id IS NULL))" in body
    assert "CHECK (kind = 'bbb_poll' OR pipeline_version IS NOT NULL)" in body


def test_relative_path_checks_on_lesson_id_and_storage_key() -> None:
    assert re.search(
        r"CHECK \(video\.is_relative_path\(lesson_id\)\)", _table_bodies()["lesson"]
    )
    assert re.search(
        r"CHECK \(video\.is_relative_path\(storage_key\)\)", _table_bodies()["upload"]
    )


def test_no_url_columns_and_no_full_urls() -> None:
    for table, body in _table_bodies().items():
        for column in _column_types(body):
            assert "url" not in column.lower(), f"{table}.{column}"
    assert "://" not in re.sub(r"'://'", "", _all_up_sql())


def test_no_grants_and_no_reference_to_shared() -> None:
    sql = _all_up_sql().upper()
    assert "GRANT" not in sql and "REVOKE" not in sql
    assert "SHARED." not in sql


def test_migrations_touch_only_the_video_schema() -> None:
    for name in re.findall(
        r"(?:TABLE|INDEX \w+ ON|FUNCTION|REFERENCES) ([\w]+)\.", _all_up_sql()
    ):
        assert name == "video"

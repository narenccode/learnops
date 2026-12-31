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
    # Release 5, FR-V-14: design section 15.4.
    "checkpoint": {
        "id",
        "lesson_id",
        "revision",
        "chapter_number",
        "chapter_start",
        "chapter_end",
        "title",
        "idnumber",
        "questions",
        "state",
        "approved_by_sub",
        "approved_at",
        "created_at",
        "updated_at",
    },
    # Release 6, FR-X-01: docs/design/player.md section 5.
    "placement": {
        "iss",
        "lti_context_id",
        "resource_link_id",
        "lesson",
        "set_by_sub",
        "set_at",
    },
    # Release 6, FR-X-13: docs/design/player.md section 5.
    "watch": {
        "lesson",
        "iss",
        "sub",
        "segments",
        "position_s",
        "mode",
        "updated_at",
        "position_order",  # 0009: the order of the save that set the position
        "position_writer",  # 0009: the random name of the page that sent it
    },
    "cue_response": {"lesson", "iss", "sub", "cue_ref", "result", "answered_at"},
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
    ("checkpoint", "state"): {"draft", "approved", "dropped", "stale"},
}

# The job kinds and step names as the Release 3 migrations create them (0004, 0005). The
# `STATE_LISTS` for these two columns are those of the CREATE TABLE statements; migration 0006
# widens both checks with `checkpoints` (design section 15.4), which the tests of 0006 below check.
WIDENED = "checkpoints"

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
    # A column added later (`ALTER TABLE ... ADD COLUMN`) is one more line of its table.
    for match in re.finditer(
        r"ALTER TABLE video\.(\w+) ADD COLUMN ([^;]+);", _all_up_sql()
    ):
        bodies[match[1]] += f"\n    {match[2]},"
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
    found |= {
        f"column:{t}.{c}"
        for t, c in re.findall(r"ALTER TABLE ([\w.]+) ADD COLUMN (\w+)", sql)
    }
    return found


def _dropped(sql: str) -> set[str]:
    sql = _strip_comments(sql)
    found = {f"schema:{s}" for s in re.findall(r"DROP SCHEMA (\w+)", sql)}
    found |= {f"table:{t}" for t in re.findall(r"DROP TABLE ([\w.]+)", sql)}
    found |= {f"index:{i}" for i in re.findall(r"DROP INDEX ([\w.]+)", sql)}
    found |= {f"function:{f}" for f in re.findall(r"DROP FUNCTION ([\w.]+)", sql)}
    found |= {
        f"column:{t}.{c}"
        for t, c in re.findall(r"ALTER TABLE ([\w.]+) DROP COLUMN (\w+)", sql)
    }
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


def test_the_tables_of_c4_5_and_section_15_exist() -> None:
    assert set(_table_bodies()) == set(COLUMNS)


@pytest.mark.parametrize("table", sorted(COLUMNS))
def test_every_column_of_the_design_is_present_and_no_other(table: str) -> None:
    assert set(_column_types(_table_bodies()[table])) == COLUMNS[table]


# The progress tables are keyed by lesson and person, the placement by the Moodle placement itself
# (player design section 5).
@pytest.mark.parametrize(
    "table", sorted(set(COLUMNS) - {"watch", "cue_response", "placement"})
)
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


# --- 0006_checkpoint (Release 5, FR-V-14; design section 15.4) ---------------------------------

CHECKPOINT_UP = MIGRATIONS / "0006_checkpoint.up.sql"
CHECKPOINT_DOWN = MIGRATIONS / "0006_checkpoint.down.sql"


def _sql(path: Path) -> str:
    return re.sub(r"\s+", " ", _strip_comments(path.read_text(encoding="utf-8")))


def test_the_checkpoint_key_is_lesson_revision_and_chapter() -> None:
    body = re.sub(r"\s+", " ", _table_bodies()["checkpoint"])
    assert "UNIQUE (lesson_id, revision, chapter_number)" in body


def test_a_checkpoint_belongs_to_a_lesson() -> None:
    body = re.sub(r"\s+", " ", _table_bodies()["checkpoint"])
    assert re.search(r"lesson_id uuid NOT NULL REFERENCES video\.lesson \(id\)", body)


def test_questions_are_a_json_array_and_the_idnumber_follows_b1_2_rule_6() -> None:
    body = re.sub(r"\s+", " ", _table_bodies()["checkpoint"])
    assert "jsonb_typeof(questions) = 'array'" in body
    assert "idnumber ~ '^[a-z0-9]+(-[a-z0-9]+)*$'" in body


def test_numbers_and_times_of_a_checkpoint_are_sane() -> None:
    body = re.sub(r"\s+", " ", _table_bodies()["checkpoint"])
    assert "CHECK (revision >= 1)" in body
    assert "CHECK (chapter_number BETWEEN 1 AND 99)" in body
    assert "CHECK (chapter_start >= 0 AND chapter_end > chapter_start)" in body


def test_an_approved_checkpoint_says_who_approved_it_and_when() -> None:
    body = re.sub(r"\s+", " ", _table_bodies()["checkpoint"])
    assert (
        "CHECK (state <> 'approved' OR (approved_by_sub IS NOT NULL AND approved_at IS NOT NULL))"
        in body
    )


@pytest.mark.parametrize(
    ("constraint", "column"), [("job_kind_check", "kind"), ("step_name_check", "name")]
)
def test_0006_widens_the_job_kind_and_step_name_checks_with_checkpoints(
    constraint: str, column: str
) -> None:
    table = "job" if column == "kind" else "step"
    up = _sql(CHECKPOINT_UP)
    assert f"ALTER TABLE video.{table} DROP CONSTRAINT {constraint}" in up
    added = re.search(
        rf"ALTER TABLE video\.{table} ADD CONSTRAINT {constraint} CHECK \({column} IN \(([^)]*)\)\)",
        up,
    )
    assert added is not None
    values = {v.strip().strip("'") for v in added[1].split(",")}
    assert values == STATE_LISTS[(table, column)] | {WIDENED}


@pytest.mark.parametrize(
    ("constraint", "column"), [("job_kind_check", "kind"), ("step_name_check", "name")]
)
def test_0006_down_narrows_the_two_checks_back(constraint: str, column: str) -> None:
    table = "job" if column == "kind" else "step"
    down = _sql(CHECKPOINT_DOWN)
    narrowed = re.search(
        rf"ALTER TABLE video\.{table} ADD CONSTRAINT {constraint} CHECK \({column} IN \(([^)]*)\)\)",
        down,
    )
    assert narrowed is not None
    values = {v.strip().strip("'") for v in narrowed[1].split(",")}
    assert values == STATE_LISTS[(table, column)]


def test_0006_down_deletes_the_checkpoint_rows_before_it_narrows_the_checks() -> None:
    down = _sql(CHECKPOINT_DOWN)
    first_alter = down.index("ALTER TABLE")
    for delete in (
        "DELETE FROM video.step WHERE name = 'checkpoints'",
        "DELETE FROM video.step WHERE job_id IN (SELECT id FROM video.job WHERE kind = 'checkpoints')",
        "DELETE FROM video.job WHERE kind = 'checkpoints'",
    ):
        assert delete in down, delete
        assert down.index(delete) < first_alter, delete
    # Steps go before the jobs they belong to (the foreign key).
    assert down.index("DELETE FROM video.step WHERE job_id IN") < down.index(
        "DELETE FROM video.job WHERE kind"
    )

"""Static checks of the grading migrations (design §5.2, §5.3; PRD OPS-07), with no database.

The columns, states and job types are written out from docs/design/grading.md §5.2 and §5.3, so
a migration that drifts from the design fails here. The layout rules are decision 0024's
(libs/db_migrate, #303): numbered from 0001, the first creates the schema, each touches only it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

from contracts.marking_table import KNOWN_CHECKS
from grading.fetch import AssignmentStatus

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
FILE_NAME = re.compile(r"(?P<version>\d{4})_[a-z0-9_]+\.(?P<direction>up|down)\.sql")

# Design §5.2, column for column: the queue tables and the fetch storage tables so far.
COLUMNS: dict[str, set[str]] = {
    "job": {
        "id",
        "run_id",
        "type",
        "site_id",
        "moodle_course_id",
        "version_id",
        "payload",
        "status",
        "attempts",
        "max_attempts",
        "run_after",
        "lease_owner",
        "lease_expires_at",
        "idempotency_key",
        "error_code",
        "requested_by",
        "created_at",
        "started_at",
        "finished_at",
    },
    "worker_heartbeat": {"worker", "host", "last_seen"},
    # Design §9.2.6: the claim cap and lease length, one row.
    "sandbox_limit": {"single", "max_concurrent", "lease_s"},
    "assignment_key": {
        "id",
        "site_id",
        "moodle_course_id",
        "cmid",
        "b1_idnumber",
        "confirmed_by",
        "confirmed_at",
    },
    # Design §4.1, §5.2 (Q71): the course's assignments as the last fetch saw them.
    "course_assignment": {
        "site_id",
        "moodle_course_id",
        "cmid",
        "name",
        "status",
        "max_grade",
        "criteria",
        "seen_at",
    },
    "marking_table_snapshot": {
        "id",
        "site_id",
        "moodle_course_id",
        "assignment_idnumber",
        "table_hash",
        "parsed",
        "fetched_at",
    },
    "submission_version": {
        "id",
        "site_id",
        "moodle_course_id",
        "assignment_idnumber",
        "learner_ref",
        "version_key",
        "moodle_snapshot",
        "marking_table_snapshot_id",
        "state",
        "created_at",
    },
    "submission_excerpt": {
        "id",
        "version_id",
        "source",
        "text",
        "truncated",
        "created_at",
        "expires_at",
    },
    # Design §5.2: one check run per version and attempt at checking, and its checks.
    "check_run": {"id", "version_id", "job_id", "created_at"},
    "submission_check": {
        "id",
        "check_run_id",
        "check_key",
        "check_name",
        "check_arg",
        "result",
        "reason_code",
        "evidence",
        "learner_originated",
        "duration_ms",
        "created_at",
    },
    # Design §5.2: drafts, the mentor's approval events and the write attempts.
    "draft_set": {
        "id",
        "version_id",
        "check_run_id",
        "model_call_id",
        "prompt_version",
        "status",
        "reason_code",
        "created_at",
    },
    "draft": {
        "id",
        "draft_set_id",
        "criterion_key",
        "score",
        "evidence",
        "feedback",
        "status",
        "flags",
    },
    "approval": {
        "id",
        "version_id",
        "draft_set_id",
        "criterion_key",
        "action",
        "based_on_event_id",
        "approver_sub",
        "before",
        "after",
        "created_at",
    },
    "write_attempt": {
        "id",
        "version_id",
        "draft_set_id",
        "idempotency_key",
        "status",
        "intended",
        "moodle_snapshot",
        "previous_state",
        "error_code",
        "created_at",
        "finished_at",
    },
    # Design §5.2 and §3.1: similarity fingerprints and flags (FR-G-04).
    "similarity_fingerprint": {
        "id",
        "version_id",
        "kind",
        "method_version",
        "fingerprint",
        "status",
        "created_at",
    },
    "similarity_flag": {
        "id",
        "version_a",
        "version_b",
        "score",
        "threshold",
        "kind",
        "method_version",
        "acknowledged_by",
        "acknowledged_at",
        "created_at",
    },
}
STATE_LISTS: dict[tuple[str, str], set[str]] = {
    ("job", "status"): {"queued", "running", "done", "failed", "cancelled"},
    # Design §5.3, "Job types and idempotency keys".
    ("job", "type"): {"fetch", "check", "http_check", "draft", "similarity", "write"},
    # Design §5.4: the main states and the side states.
    ("submission_version", "state"): {
        "fetched",
        "checked",
        "drafted",
        "in_review",
        "approved",
        "write_queued",
        "written",
        "write_unknown",
        "conflict",
        "refused",
        "stale",
    },
    ("submission_excerpt", "source"): {"readme", "report"},
    # PRD C3.5: the six checks; an unknown name is an error (module rule 3).
    ("submission_check", "check_name"): set(KNOWN_CHECKS),
    ("submission_check", "result"): {"pass", "fail", "error"},
    ("draft_set", "status"): {"ok", "unavailable", "discarded"},
    ("draft", "status"): {"ok", "flagged", "unavailable"},
    ("approval", "action"): {"approve", "edit", "reject", "revoke"},
    ("write_attempt", "status"): {
        "intent",
        "written",
        "unknown",
        "conflict",
        "refused",
        "mismatch",
    },
    ("similarity_fingerprint", "kind"): {"code", "report"},
    ("similarity_fingerprint", "status"): {"ok", "not_checked"},
    ("similarity_flag", "kind"): {"code", "report"},
    # The fetch's own statuses (grading/fetch.py), so the saved list can never hold another.
    ("course_assignment", "status"): set(get_args(AssignmentStatus)),
}
TIME_COLUMNS = {
    (table, column)
    for table, columns in COLUMNS.items()
    for column in columns
    if column.endswith("_at") or column in ("run_after", "last_seen")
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
    return {
        match[1]: match[2]
        for match in re.finditer(
            r"CREATE TABLE grading\.(\w+)\s*\((.*?)\n\);", _all_up_sql(), re.DOTALL
        )
    }


def _column_types(body: str) -> dict[str, str]:
    """One column per line: `name type ...`; constraint lines start with an upper-case word."""
    columns: dict[str, str] = {}
    for line in body.splitlines():
        words = line.strip().rstrip(",").split()
        if len(words) < 2 or not re.fullmatch(r"[a-z_][a-z0-9_]*", words[0]):
            continue
        columns[words[0]] = " ".join(words[1:])
    return columns


def _created(sql: str) -> set[str]:
    sql = _strip_comments(sql)
    found = {f"schema:{s}" for s in re.findall(r"CREATE SCHEMA (\w+)", sql)}
    found |= {f"table:{t}" for t in re.findall(r"CREATE TABLE ([\w.]+)", sql)}
    # An index lives in its table's schema and cannot be qualified in CREATE INDEX.
    found |= {
        f"index:grading.{i}" for i in re.findall(r"CREATE (?:UNIQUE )?INDEX (\w+)", sql)
    }
    found |= {
        f"constraint:{table}.{c}"
        for table, c in re.findall(
            r"ALTER\s+TABLE\s+([\w.]+)\s+ADD\s+CONSTRAINT\s+(\w+)", sql
        )
    }
    found |= {f"function:{f}" for f in re.findall(r"CREATE FUNCTION ([\w.]+)\(", sql)}
    found |= {
        f"trigger:{table}.{t}"
        for t, table in re.findall(r"CREATE TRIGGER (\w+) .*? ON ([\w.]+)", sql)
    }
    return found


def _dropped(sql: str) -> set[str]:
    sql = _strip_comments(sql)
    found = {f"schema:{s}" for s in re.findall(r"DROP SCHEMA (\w+)", sql)}
    found |= {f"table:{t}" for t in re.findall(r"DROP TABLE ([\w.]+)", sql)}
    found |= {f"index:{i}" for i in re.findall(r"DROP INDEX ([\w.]+)", sql)}
    found |= {
        f"constraint:{table}.{c}"
        for table, c in re.findall(
            r"ALTER\s+TABLE\s+([\w.]+)\s+DROP\s+CONSTRAINT\s+(\w+)", sql
        )
    }
    found |= {f"function:{f}" for f in re.findall(r"DROP FUNCTION ([\w.]+)\(", sql)}
    found |= {
        f"trigger:{table}.{t}"
        for t, table in re.findall(r"DROP TRIGGER (\w+) ON ([\w.]+)", sql)
    }
    return found


def _altered(sql: str) -> set[str]:
    """Functions whose settings a script changes: a down must set back every one its up changed."""
    return set(
        re.findall(r"ALTER FUNCTION ([\w.]+\([^)]*\)) SET", _strip_comments(sql))
    )


def _pairs() -> dict[str, dict[str, Path]]:
    pairs: dict[str, dict[str, Path]] = {}
    for path in _files():
        match = FILE_NAME.fullmatch(path.name)
        assert (
            match is not None
        ), f"{path.name} does not follow NNNN_words.(up|down).sql"
        pairs.setdefault(path.name.rsplit(".", 2)[0], {})[match["direction"]] = path
    return pairs


def _body(table: str) -> str:
    return re.sub(r"\s+", " ", _table_bodies()[table])


def test_every_file_name_follows_decision_0024() -> None:
    assert _files(), f"no migrations in {MIGRATIONS}"
    for path in MIGRATIONS.iterdir():
        assert FILE_NAME.fullmatch(path.name) or path.name == "README.md", path.name


def test_every_up_has_a_down_and_the_numbers_have_no_gaps() -> None:
    for stem, directions in _pairs().items():
        assert set(directions) == {
            "up",
            "down",
        }, f"{stem} has only {sorted(directions)}"
    versions = [int(stem[:4]) for stem in sorted(_pairs())]
    assert versions == list(range(1, len(versions) + 1))


def test_the_first_migration_creates_the_grading_schema() -> None:
    first = _pairs()[sorted(_pairs())[0]]["up"].read_text(encoding="utf-8")
    assert re.search(r"CREATE SCHEMA grading\b", _strip_comments(first))


@pytest.mark.parametrize("stem", sorted(_pairs()) or ["none"])
def test_each_down_drops_exactly_what_its_up_creates(stem: str) -> None:
    pair = _pairs()[stem]
    up, down = (pair[d].read_text(encoding="utf-8") for d in ("up", "down"))
    created, altered = _created(up), _altered(up)
    assert created or altered, f"{stem} creates and changes nothing"
    assert _dropped(down) == created
    assert _altered(down) == altered


def test_down_scripts_never_cascade() -> None:
    for path in _files():
        if ".down." in path.name:
            sql = _strip_comments(path.read_text(encoding="utf-8")).upper()
            assert "CASCADE" not in sql, path.name


def test_the_built_tables_and_no_other_exist() -> None:
    assert set(_table_bodies()) == set(COLUMNS)


@pytest.mark.parametrize("table", sorted(COLUMNS))
def test_every_column_of_the_design_is_present_and_no_other(table: str) -> None:
    assert set(_column_types(_table_bodies()[table])) == COLUMNS[table]


def test_the_job_key_is_a_generated_uuid_and_run_id_is_required() -> None:
    columns = _column_types(_table_bodies()["job"])
    assert columns["id"] == "uuid PRIMARY KEY DEFAULT gen_random_uuid()"
    assert columns["run_id"].startswith("uuid NOT NULL")


@pytest.mark.parametrize(("table", "column"), sorted(TIME_COLUMNS))
def test_every_time_is_timestamptz(table: str, column: str) -> None:
    assert _column_types(_table_bodies()[table])[column].startswith("timestamptz")


@pytest.mark.parametrize(("table", "column"), sorted(STATE_LISTS))
def test_every_state_list_is_a_check_with_exactly_the_design_values(
    table: str, column: str
) -> None:
    lists = re.findall(rf"CHECK \({column} IN \(([^)]*)\)\)", _table_bodies()[table])
    assert len(lists) == 1, f"{table}.{column}: expected one CHECK ... IN (...)"
    assert {v.strip().strip("'") for v in lists[0].split(",")} == STATE_LISTS[
        (table, column)
    ]


def test_the_job_rules_of_design_5_3() -> None:
    body = _body("job")
    # Queuing the same key returns the existing job: one row per key, and the key names its type.
    assert "UNIQUE" in _column_types(_table_bodies()["job"])["idempotency_key"]
    assert "CHECK (starts_with(idempotency_key, type || ':'))" in body
    # A write job is never retried by a lease expiry or a backoff: max_attempts is 1.
    assert "CHECK (type <> 'write' OR max_attempts = 1)" in body
    # max_attempts alone does not stop a second claim (review on #404).
    assert "CHECK (type <> 'write' OR attempts <= 1)" in body
    assert "CHECK (attempts >= 0 AND max_attempts >= 1)" in body
    # A lease has an owner and an expiry together; a running job holds one.
    assert "CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL))" in body
    assert "CHECK (status <> 'running' OR lease_owner IS NOT NULL)" in body
    # Only fetch and similarity are not about one submission version (design §5.3 table).
    assert "CHECK ((type IN ('fetch', 'similarity')) = (version_id IS NULL))" in body
    assert "CHECK (jsonb_typeof(payload) = 'object')" in body


def test_the_claim_index_of_design_5_3() -> None:
    """Claiming: queued and due, or running with an expired lease."""
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert re.search(r"CREATE INDEX \w+ ON grading\.job \(status, run_after\)", sql)
    assert re.search(
        r"CREATE INDEX \w+ ON grading\.job \(status, lease_expires_at\)", sql
    )
    assert re.search(r"CREATE INDEX \w+ ON grading\.job \(run_id\)", sql)


def test_the_heartbeat_key_is_worker_and_host() -> None:
    assert "PRIMARY KEY (worker, host)" in _body("worker_heartbeat")


def test_no_url_columns_no_grants_and_only_the_grading_schema() -> None:
    sql = _all_up_sql()
    for table, body in _table_bodies().items():
        for column in _column_types(body):
            assert "url" not in column.lower(), f"{table}.{column}"
    # Statements only: 'revoke' is also one of the approval actions, inside quotes.
    statements = re.sub(r"'[^']*'", "''", sql).upper()
    # The one exception (design §9.2.6): a new function is taken away from PUBLIC where it is made.
    statements = re.sub(
        r"REVOKE ALL ON FUNCTION GRADING\.\w+\([^)]*\) FROM PUBLIC;", "", statements
    )
    assert not re.search(r"\b(GRANT|REVOKE)\b", statements)
    for name in re.findall(r"(?:TABLE|INDEX \w+ ON|REFERENCES) (\w+)\.", sql):
        assert name == "grading"


# --- the fetch storage tables (design §5.1, §5.2, §5.4, §9.5) -----------------------------------


@pytest.mark.parametrize(
    "table",
    [
        "assignment_key",
        "marking_table_snapshot",
        "submission_version",
        "submission_excerpt",
        "check_run",
        "submission_check",
        "draft_set",
        "draft",
        "approval",
        "write_attempt",
    ],
)
def test_each_storage_table_has_a_generated_uuid_key(table: str) -> None:
    columns = _column_types(_table_bodies()[table])
    assert columns["id"] == "uuid PRIMARY KEY DEFAULT gen_random_uuid()"


def test_the_assignment_key_is_one_pair_per_cmid_and_per_idnumber() -> None:
    body = _body("assignment_key")
    assert "UNIQUE (site_id, moodle_course_id, cmid)" in body
    assert "UNIQUE (site_id, moodle_course_id, b1_idnumber)" in body
    assert (
        "NOT NULL" in _column_types(_table_bodies()["assignment_key"])["confirmed_by"]
    )


def test_the_saved_assignment_list_is_one_row_per_cmid_of_a_course() -> None:
    body = _body("course_assignment")
    assert "PRIMARY KEY (site_id, moodle_course_id, cmid)" in body
    assert "CHECK (char_length(name) <= 255)" in body
    assert "CHECK (criteria >= 0)" in body


def test_a_snapshot_is_one_row_per_table_hash() -> None:
    body = _body("marking_table_snapshot")
    assert "UNIQUE (site_id, moodle_course_id, assignment_idnumber, table_hash)" in body
    assert "CHECK (table_hash ~ '^[0-9a-f]{64}$')" in body


def test_a_version_is_unique_and_its_snapshot_is_of_the_same_assignment() -> None:
    body = _body("submission_version")
    assert (
        "UNIQUE (site_id, moodle_course_id, assignment_idnumber, learner_ref, version_key)"
        in body
    )
    assert (
        "FOREIGN KEY (marking_table_snapshot_id, site_id, moodle_course_id, "
        "assignment_idnumber) REFERENCES grading.marking_table_snapshot (id, site_id, "
        "moodle_course_id, assignment_idnumber)" in body
    )
    # The learner is a Moodle user id, never a name or an email (design §5.1).
    assert _column_types(_table_bodies()["submission_version"])[
        "learner_ref"
    ].startswith("bigint")


def test_a_job_about_a_version_names_one_that_exists() -> None:
    """The foreign key #404 left for this table (design §5.2)."""
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert (
        "ALTER TABLE grading.job ADD CONSTRAINT job_version_fk FOREIGN KEY (version_id) "
        "REFERENCES grading.submission_version (id)" in sql
    )


def test_an_excerpt_is_one_per_source_and_expires() -> None:
    body = _body("submission_excerpt")
    assert "UNIQUE (version_id, source)" in body
    assert "CHECK (expires_at > created_at)" in body
    columns = _column_types(_table_bodies()["submission_excerpt"])
    assert columns["expires_at"].startswith("timestamptz NOT NULL")
    assert "REFERENCES grading.submission_version (id)" in columns["version_id"]
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert re.search(
        r"CREATE INDEX \w+ ON grading\.submission_excerpt \(expires_at\)", sql
    )


# --- the check result tables (design §5.2; PRD C3.5) ---------------------------------------------


def test_a_check_run_belongs_to_a_version_and_its_checks_to_the_run() -> None:
    runs = _column_types(_table_bodies()["check_run"])
    assert "NOT NULL REFERENCES grading.submission_version (id)" in runs["version_id"]
    assert (
        runs["job_id"] == "uuid REFERENCES grading.job (id)"
    )  # none when started by hand
    checks = _column_types(_table_bodies()["submission_check"])
    assert "NOT NULL REFERENCES grading.check_run (id)" in checks["check_run_id"]
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert re.search(r"CREATE INDEX \w+ ON grading\.check_run \(version_id\)", sql)


def test_a_check_is_one_per_key_says_why_unless_it_passed_and_keeps_short_evidence() -> (
    None
):
    body = _body("submission_check")
    assert "UNIQUE (check_run_id, check_key)" in body
    assert "CHECK ((result = 'pass') = (reason_code IS NULL))" in body
    columns = _column_types(_table_bodies()["submission_check"])
    assert "CHECK (char_length(evidence) <= 500)" in columns["evidence"]
    assert columns["learner_originated"] == "boolean NOT NULL"
    assert "CHECK (duration_ms >= 0)" in columns["duration_ms"]
    # '<criterion number>.<check number>', both from 1.
    assert (
        r"CHECK (check_key ~ '^[1-9][0-9]{0,2}\.[1-9][0-9]{0,1}$')"
        in columns["check_key"]
    )


# --- drafts, approvals and write attempts (design §5.2, §5.3, §10.1) ------------------------------


def test_a_draft_is_one_per_criterion_and_has_a_score_only_when_available() -> None:
    body = _body("draft")
    assert "UNIQUE (draft_set_id, criterion_key)" in body
    assert "CHECK ((status = 'unavailable') = (score IS NULL))" in body
    assert "CHECK (score >= 0)" in _column_types(_table_bodies()["draft"])["score"]
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert (
        "CONSTRAINT draft_score_finite_check CHECK (score IS NULL OR score < 'Infinity'::numeric)"
        in sql
    )
    assert (
        "CONSTRAINT draft_score_has_evidence CHECK ( (score IS NULL) OR jsonb_array_length(evidence) > 0)"
        in sql
    )
    assert "CHECK ((status = 'ok') = (reason_code IS NULL))" in _body("draft_set")
    assert "CONSTRAINT draft_set_id_version_unique UNIQUE (id, version_id)" in _body(
        "draft_set"
    )
    assert (
        "CONSTRAINT draft_set_check_run_version_fk FOREIGN KEY (check_run_id, version_id)"
        in _body("draft_set")
    )


def test_approvals_are_append_only_and_one_per_prior_event() -> None:
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert (
        "CREATE TRIGGER approval_append_only BEFORE UPDATE OR DELETE ON grading.approval"
        in sql
    )
    assert (
        "CREATE TRIGGER approval_no_truncate BEFORE TRUNCATE ON grading.approval" in sql
    )
    assert re.search(
        r"CREATE UNIQUE INDEX approval_one_per_prior_event ON grading\.approval "
        r"\(draft_set_id, criterion_key, coalesce\(based_on_event_id, "
        r"'00000000-0000-0000-0000-000000000000'::uuid\)\)",
        sql,
    )
    columns = _column_types(_table_bodies()["approval"])
    assert columns["based_on_event_id"] == "uuid"
    assert columns["approver_sub"].startswith("text NOT NULL")
    assert "FOREIGN KEY (draft_set_id, version_id)" in _body("approval")
    assert "FOREIGN KEY (draft_set_id, criterion_key)" in _body("approval")
    assert "FOREIGN KEY (based_on_event_id, draft_set_id, criterion_key)" in _body(
        "approval"
    )


def test_a_write_attempt_is_once_per_key_and_ends_with_a_reason_when_not_written() -> (
    None
):
    body = _body("write_attempt")
    assert "idempotency_key text NOT NULL UNIQUE" in body
    assert "CHECK ((status = 'intent') = (finished_at IS NULL))" in body
    assert (
        "CHECK ( status NOT IN ('refused', 'conflict', 'mismatch') OR error_code IS NOT NULL)"
        in body
    )
    assert "FOREIGN KEY (draft_set_id, version_id)" in body


def test_a_fingerprint_is_one_per_method_and_empty_unless_ok() -> None:
    body = _body("similarity_fingerprint")
    assert "UNIQUE (version_id, kind, method_version)" in body
    assert "CHECK ((status = 'ok') OR fingerprint = '{}'::jsonb)" in body
    assert "CHECK (jsonb_typeof(fingerprint) = 'object')" in body
    assert "REFERENCES grading.submission_version (id)" in body


def test_a_flag_is_one_ordered_pair_that_reaches_its_threshold() -> None:
    body = _body("similarity_flag")
    assert "CHECK (version_a < version_b)" in body
    assert "CHECK (score >= threshold)" in body
    assert "CHECK (score >= 0 AND score <= 1)" in body
    assert "CHECK (threshold > 0 AND threshold <= 1)" in body
    assert "CHECK ((acknowledged_by IS NULL) = (acknowledged_at IS NULL))" in body
    assert "UNIQUE (version_a, version_b, kind, method_version)" in body
    sql = re.sub(r"\s+", " ", _all_up_sql())
    assert (
        "CREATE INDEX similarity_flag_version_b_idx ON grading.similarity_flag (version_b)"
        in sql
    )

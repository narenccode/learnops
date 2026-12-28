"""The Grading application role's SQL (design §5.3 "Roles"; the guide on #112, 20 Dec 2026), read as text:
every Grading table has its line, nothing forbidden is granted, and no password is in the file."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLE_SQL = (ROOT / "db" / "grading_app_role.sql").read_text(encoding="utf-8")
UNDO_SQL = (ROOT / "db" / "grading_app_role_undo.sql").read_text(encoding="utf-8")
GRANT = re.compile(r"^GRANT (.+) ON (?:SCHEMA )?([a-z_.]+) TO grading_app;$")
FUNCTION_GRANT = re.compile(
    r"^GRANT EXECUTE ON FUNCTION ([a-z_.]+\(\)) TO grading_app;$"
)


def code(text: str) -> str:
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("--")
    )


def grants() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for line in code(ROLE_SQL).splitlines():
        if line.startswith("GRANT") and not FUNCTION_GRANT.match(line):
            match = GRANT.match(line)
            assert match, f"one grant per line, to grading_app only: {line}"
            found.setdefault(match.group(2), []).append(match.group(1))
    return found


def function_grants() -> list[str]:
    return [
        m.group(1)
        for line in code(ROLE_SQL).splitlines()
        if (m := FUNCTION_GRANT.match(line))
    ]


def not_granted_yet() -> set[str]:
    """Tables no code uses yet, named on purpose so a forgotten table still fails the test."""
    return set(re.findall(r"^-- No grant yet: (grading\.[a-z_]+)$", ROLE_SQL, re.M))


def migration_tables() -> set[str]:
    tables: set[str] = set()
    for up in (ROOT / "migrations").glob("*.up.sql"):
        tables |= set(
            re.findall(
                r"CREATE TABLE (grading\.[a-z_]+)", up.read_text(encoding="utf-8")
            )
        )
    return tables


def test_every_grading_table_has_a_grant_line_or_is_named_as_not_granted_yet() -> None:
    granted = {t for t in grants() if t.startswith("grading.")}
    assert granted | not_granted_yet() == migration_tables()
    assert not granted & not_granted_yet()


def test_only_three_shared_tables_and_the_two_schemas_are_reached() -> None:
    shared = {t for t in grants() if t.startswith("shared.")}
    assert shared == {"shared.course_link", "shared.audit_log", "shared.model_calls"}
    assert grants()["grading"] == ["USAGE"] and grants()["shared"] == ["USAGE"]


def test_nothing_forbidden_is_granted() -> None:
    every = " ".join(" ".join(p) for p in grants().values())
    for word in ("ALL", "TRUNCATE", "REFERENCES", "TRIGGER", "CREATE", "MAINTAIN"):
        assert not re.search(rf"\b{word}\b", every), word
    table_grants = grants()
    assert table_grants["grading.approval"] == ["SELECT, INSERT"]  # append-only
    assert table_grants["shared.audit_log"] == ["INSERT"]
    assert table_grants["shared.course_link"] == ["SELECT"]
    assert table_grants["shared.model_calls"] == ["INSERT", "SELECT (id)"]
    deletes = {t for t, p in table_grants.items() if any("DELETE" in x for x in p)}
    assert deletes == {
        "grading.submission_excerpt",
        "grading.submission_check",
        "grading.similarity_fingerprint",
        "grading.course_assignment",
        "grading.similarity_flag",
    }  # retention, and the fetch replacing a course's saved assignment list
    # A confirmation is added once and never changed or deleted by the role.
    assert table_grants["grading.assignment_key"] == ["SELECT, INSERT"]


def test_the_two_functions_the_role_may_call_are_the_hosted_spend_sum_and_its_unknown_cost_count() -> (
    None
):
    # The budget guard (design §4.2) reads the spend through it; the role cannot read the costs itself.
    assert function_grants() == [
        "shared.hosted_spend_usd()",
        "shared.hosted_unreconciled_attempts()",
    ]
    assert "REVOKE ALL ON FUNCTION shared.hosted_spend_usd() FROM grading_app;" in code(
        ROLE_SQL
    )
    assert (
        "REVOKE ALL ON FUNCTION shared.hosted_spend_usd() FROM grading_app;" in UNDO_SQL
    )
    assert (
        "REVOKE ALL ON FUNCTION shared.hosted_unreconciled_attempts() FROM grading_app;"
        in UNDO_SQL
    )


def test_the_role_can_log_in_and_nothing_more() -> None:
    assert (
        "CREATE ROLE grading_app;" in ROLE_SQL
    )  # attributes come from the ALTER, every run
    fixes = re.findall(r"fix := fix \|\| ' ([A-Z -1]+)';", ROLE_SQL)
    assert fixes == [
        "LOGIN",
        "NOSUPERUSER",
        "NOCREATEDB",
        "NOCREATEROLE",
        "NOREPLICATION",
        "NOBYPASSRLS",
        "INHERIT",
        "CONNECTION LIMIT -1",
    ]
    assert "EXECUTE 'ALTER ROLE grading_app' || fix;" in ROLE_SQL
    # Membership in either direction or an owned object stops the file.
    assert "pg_auth_members WHERE member = 'grading_app'::regrole" in ROLE_SQL
    assert "pg_auth_members WHERE roleid = 'grading_app'::regrole" in ROLE_SQL
    for owned in ("relowner", "nspowner", "proowner", "typowner", "datdba", "spcowner"):
        assert f"{owned} = 'grading_app'::regrole" in ROLE_SQL
    assert ROLE_SQL.count("RAISE EXCEPTION") == 3


def test_no_password_or_connection_address_is_in_either_file() -> None:
    for text in (code(ROLE_SQL), code(UNDO_SQL)):
        assert "PASSWORD" not in text.upper()
        assert "postgresql://" not in text and "@" not in text


def test_both_files_run_in_one_transaction_and_undo_takes_everything_away() -> None:
    for text in (code(ROLE_SQL), code(UNDO_SQL)):
        assert text.strip().startswith("BEGIN;") and text.strip().endswith("COMMIT;")
    assert "DROP ROLE grading_app;" in UNDO_SQL
    for schema in ("grading", "shared"):
        assert (
            f"REVOKE ALL ON ALL TABLES IN SCHEMA {schema} FROM grading_app;" in UNDO_SQL
        )

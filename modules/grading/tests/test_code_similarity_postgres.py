"""Code similarity from the helper's output to a flag, on PostgreSQL 16 (FR-G-04; design 3.1, 9.2.6).

The path under test: the fingerprint helper prints a document, the sandbox submit function stores its
`fingerprint` object, the similarity job compares the cohort, and the review view's query and the
bulk-approve rule see the flag. Skipped unless TEST_DATABASE_URL names an EMPTY throwaway database and
psycopg is installed. Test data only: the repositories are made-up text, and nothing is run.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from grading.jobs import similarity_job
from grading.sandbox.fingerprint_helper import MAX_VALUE_BYTES, fingerprint_document
from grading.similarity.code_fingerprint import code_method_version
from grading.similarity.fingerprint import Method
from grading.similarity.settings import SimilaritySettings
from grading.web.review_route import SIMILAR
from test_grading_sandbox_claim_postgres import (  # the same database, role and helpers
    URL,
    VERSION,
    _claim,
    database,
    db,
    sandbox,
)
from test_similarity_code_fingerprint import LIBRARY, WEATHER, write

__all__ = ["database", "db", "sandbox"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

SITE, COURSE, ASSIGNMENT = "moodle53", 6, "week-2-project"
SNAPSHOT = uuid.UUID(int=8)  # the marking table the shared database already has
SETTINGS = SimilaritySettings()  # k 7, window 4, code threshold 0.5
CODE_METHOD = code_method_version(SETTINGS.method)

RENAMED = (
    LIBRARY.replace("Library", "Shelf")
    .replace("books", "stock")
    .replace("title", "name")
    .replace("pupil", "reader")
)
AREA = "def area(w, h):\n    if w < 0 or h < 0:\n        raise ValueError('size')\n    return w * h\n"
TOTALS = "total = 0\nfor line in open('data.txt'):\n    parts = line.split(',')\n    total += float(parts[1])\nprint(total)\n"


@pytest.fixture(autouse=True)
def clean(db: Any) -> Any:
    def wipe() -> None:
        for table in (
            "grading.similarity_flag",
            "grading.similarity_fingerprint",
            "grading.submission_check",
            "grading.submission_excerpt",
            "grading.check_run",
        ):
            db.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
        db.execute("DELETE FROM grading.job")  # jobs refer to versions
        db.execute("DELETE FROM grading.submission_version WHERE id <> %s", [VERSION])

    wipe()
    yield db
    wipe()


def new_version(db: Any, learner: int) -> uuid.UUID:
    return db.execute(
        "INSERT INTO grading.submission_version (site_id, moodle_course_id, assignment_idnumber, "
        "learner_ref, version_key, moodle_snapshot, marking_table_snapshot_id) "
        "VALUES (%s, %s, %s, %s, %s, '{}'::jsonb, %s) RETURNING id",
        (SITE, COURSE, ASSIGNMENT, learner, f"0:{learner}", SNAPSHOT),
    ).fetchone()[0]


def submit(sandbox: Any, db: Any, version_id: uuid.UUID, fingerprint: Any) -> str:
    """What the sandbox worker will do: hold a check job for the version and submit its result."""
    run = db.execute(
        "INSERT INTO grading.check_run (version_id) VALUES (%s) RETURNING id",
        [version_id],
    ).fetchone()[0]
    payload = {
        "check_run": str(run),
        "repo_url": "https://git.example.test/a/b",
        "checks": [],
    }
    db.execute(
        "INSERT INTO grading.job (run_id, type, site_id, moodle_course_id, version_id, payload, "
        "max_attempts, idempotency_key) VALUES (%s, 'check', %s, %s, %s, %s::jsonb, 3, %s)",
        [
            uuid.uuid4(),
            SITE,
            COURSE,
            version_id,
            json.dumps(payload),
            f"check:{uuid.uuid4()}",
        ],
    )
    job, token, _, _ = _claim(sandbox)
    row = sandbox.execute(
        "SELECT grading.sandbox_submit(%s, %s, '[]'::jsonb, 'ok', NULL, %s::jsonb)",
        [job, token, json.dumps(fingerprint)],
    ).fetchone()
    return str(row[0])


def fingerprinted(
    tmp_path: Path, files: dict[str, str], starter: frozenset[str] = frozenset()
) -> dict[str, Any]:
    folder = write(tmp_path / uuid.uuid4().hex, files)
    _, document = fingerprint_document(folder, SETTINGS.method, starter)
    return document["fingerprint"]  # type: ignore[no-any-return]


def enroll(
    db: Any,
    sandbox: Any,
    tmp_path: Path,
    learner: int,
    files: dict[str, str],
    starter: frozenset[str] = frozenset(),
) -> uuid.UUID:
    version_id = new_version(db, learner)
    assert (
        submit(sandbox, db, version_id, fingerprinted(tmp_path, files, starter)) == "ok"
    )
    return version_id


def compare(db: Any) -> similarity_job.Outcome:
    return similarity_job.compare_cohort(db, SITE, COURSE, ASSIGNMENT, SETTINGS)


def flags(db: Any) -> list[tuple[Any, ...]]:
    return db.execute(
        "SELECT version_a, version_b, kind, score, method_version "
        "FROM grading.similarity_flag ORDER BY version_a, version_b"
    ).fetchall()


# --- the path from the helper to a flag ----------------------------------------------------------


def test_a_renamed_copy_is_flagged_and_an_unrelated_program_is_not(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    original = enroll(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    copy = enroll(db, sandbox, tmp_path, 32, {"shelf.py": RENAMED})
    other = enroll(db, sandbox, tmp_path, 33, {"w.py": WEATHER})
    outcome = compare(db)
    assert outcome.compared["code"] == 3 and outcome.stored == 1
    (row,) = flags(db)
    assert (row[0], row[1]) == tuple(sorted([original, copy]))
    assert row[2] == "code" and row[3] >= 0.9 and row[4] == CODE_METHOD
    assert other not in row[:2]


def test_the_code_method_version_is_stored_with_the_fingerprint(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    version_id = enroll(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    assert db.execute(
        "SELECT kind, method_version, status FROM grading.similarity_fingerprint "
        "WHERE version_id = %s",
        [version_id],
    ).fetchall() == [("code", CODE_METHOD, "ok")]
    assert CODE_METHOD == "winnow1-k7-w4-code1"


def test_a_file_shared_by_everyone_is_not_a_match_when_it_is_a_starter_file(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    import hashlib

    starter = frozenset({hashlib.sha256(LIBRARY.encode("utf-8")).hexdigest()})
    enroll(db, sandbox, tmp_path, 31, {"starter.py": LIBRARY, "own.py": AREA}, starter)
    enroll(
        db, sandbox, tmp_path, 32, {"starter.py": LIBRARY, "own.py": TOTALS}, starter
    )
    assert compare(db).stored == 0 and flags(db) == []


def test_the_same_shared_file_is_a_match_when_it_is_not_listed_as_a_starter(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    enroll(db, sandbox, tmp_path, 31, {"starter.py": LIBRARY, "own.py": AREA})
    enroll(db, sandbox, tmp_path, 32, {"starter.py": LIBRARY, "own.py": TOTALS})
    assert compare(db).stored == 1


def test_a_repository_that_could_not_be_fingerprinted_is_not_checked_never_clean(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    a = enroll(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    b = new_version(db, 32)
    empty = fingerprinted(tmp_path, {".git/config": "x\n"})
    assert empty["status"] == "not_checked" and empty["value"] == {}
    assert submit(sandbox, db, b, empty) == "ok"
    outcome = compare(db)
    # `a` is the only one with a fingerprint; `b` and the shared database's own version have none.
    assert outcome.compared["code"] == 1 and outcome.stored == 0 and flags(db) == []
    assert db.execute(
        "SELECT status FROM grading.similarity_fingerprint WHERE version_id = %s", [b]
    ).fetchone() == ("not_checked",)
    assert a != b


# --- what the mentor's pages and bulk approve see ------------------------------------------------


def test_the_review_query_lists_the_code_flag_from_either_side(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    a = enroll(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    b = enroll(db, sandbox, tmp_path, 32, {"shelf.py": RENAMED})
    compare(db)
    for mine, theirs, learner in ((a, b, 32), (b, a, 31)):
        (row,) = db.execute(SIMILAR, {"v": mine}).fetchall()
        assert row[1] == "code" and row[2] >= 0.9 and row[4] == theirs
        assert row[5] == learner and row[7] is None  # not acknowledged yet


def test_an_unacknowledged_code_flag_keeps_both_versions_out_of_bulk_approve(
    db: Any, sandbox: Any, tmp_path: Path
) -> None:
    a = enroll(db, sandbox, tmp_path, 31, {"lib.py": LIBRARY})
    b = enroll(db, sandbox, tmp_path, 32, {"shelf.py": RENAMED})
    compare(db)
    # The rule bulk approve applies (approve_route.py): a flag with no acknowledgement on either side.
    sql = (
        "SELECT 1 FROM grading.similarity_flag WHERE (version_a = %s OR version_b = %s) "
        "AND acknowledged_at IS NULL LIMIT 1"
    )
    assert db.execute(sql, (a, a)).fetchone() and db.execute(sql, (b, b)).fetchone()
    db.execute(
        "UPDATE grading.similarity_flag SET acknowledged_by = 'mentor', acknowledged_at = now()"
    )
    assert not db.execute(sql, (a, a)).fetchone()


# --- the size the database accepts ---------------------------------------------------------------


def value_of_size(size: int) -> dict[str, Any]:
    """A fingerprint value whose jsonb text is exactly `size` bytes."""
    base = len(json.dumps({"hashes": [[1, "", 1]]}))
    return {"hashes": [[1, "x" * (size - base), 1]]}


def test_a_value_of_exactly_the_limit_is_accepted_and_one_byte_more_is_refused(
    db: Any, sandbox: Any
) -> None:
    for size, expected in (
        (MAX_VALUE_BYTES, "ok"),
        (MAX_VALUE_BYTES + 1, "bad_fingerprint"),
    ):
        value = value_of_size(size)
        measured = db.execute(
            "SELECT octet_length((%s::jsonb)::text)", [json.dumps(value)]
        ).fetchone()[0]
        assert measured == size  # PostgreSQL measures it the way the helper does
        version_id = new_version(db, 40 + size % 7)
        fingerprint = {"method_version": CODE_METHOD, "status": "ok", "value": value}
        assert submit(sandbox, db, version_id, fingerprint) == expected
        db.execute("DELETE FROM grading.similarity_fingerprint")
        db.execute("DELETE FROM grading.job")
        db.execute("DELETE FROM grading.check_run")
        db.execute("DELETE FROM grading.submission_version WHERE id = %s", [version_id])


def test_the_helper_value_is_measured_like_the_database_for_non_ascii_paths(
    db: Any, tmp_path: Path
) -> None:
    document = fingerprinted(tmp_path, {"café/naïve.py": LIBRARY, "src/w.py": WEATHER})
    text = json.dumps(document["value"], ensure_ascii=False)
    assert db.execute(
        "SELECT octet_length((%s::jsonb)::text)", [json.dumps(document["value"])]
    ).fetchone()[0] == len(text.encode("utf-8"))
    assert Method(7, 4).version in document["method_version"]

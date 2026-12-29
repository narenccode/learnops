"""The helper's size measure against the real database (FR-G-04; design 9.2.2, migration 0013).

The submit function refuses a fingerprint whose `value` is over 262,144 bytes of jsonb text:
`octet_length(p_fingerprint ->> 'value')`. The helper measures the same thing in Python (`_value_bytes`).
These tests ask a real PostgreSQL 16 for that length and compare. Skipped unless TEST_DATABASE_URL names an
EMPTY throwaway database. Test data only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_grading_sandbox_claim_postgres import URL, database, db, sandbox
from test_similarity_code_fingerprint import LIBRARY, WEATHER, write

from grading.sandbox.fingerprint_helper import _value_bytes, fingerprint_document
from grading.similarity.fingerprint import Method

__all__ = ["database", "db", "sandbox"]
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

SAMPLES = {
    "plain": {"a.py": LIBRARY, "b.py": WEATHER},
    "spaces and accents in paths": {"my file é.py": LIBRARY, "dir ü/ñ.py": WEATHER},
    "cjk and an emoji path": {"数据/代码 🙂.py": LIBRARY},
    "many files": {
        f"m{i}.py": LIBRARY.replace("Library", f"Shelf{i}") for i in range(30)
    },
}


def database_length(db: Any, value: dict[str, Any]) -> int:
    """What the submit function computes: the length of the `value` member as text."""
    document = json.dumps({"method_version": "x", "status": "ok", "value": value})
    return int(
        db.execute(
            "SELECT pg_catalog.octet_length((%s::jsonb) ->> 'value')", [document]
        ).fetchone()[0]
    )


@pytest.mark.parametrize("name", list(SAMPLES))
def test_the_helpers_size_is_the_databases_size_byte_for_byte(
    db: Any, tmp_path: Path, name: str
) -> None:
    folder = write(tmp_path / "r", SAMPLES[name])
    code, document = fingerprint_document(folder, Method(7, 4), frozenset())
    assert code == 0
    value = document["fingerprint"]["value"]
    assert _value_bytes(value) == database_length(db, value)
    assert _value_bytes(value) > 1000  # a real value, not an empty one


def test_a_non_ascii_path_counts_its_utf8_bytes(db: Any) -> None:
    """The limit is in bytes, not characters: `é` is 2 and `🙂` is 4 bytes."""
    value = {"hashes": [[1, "é🙂", 1]]}
    assert _value_bytes(value) == database_length(db, value)
    assert _value_bytes(value) == len('{"hashes": [[1, "", 1]]}') + 2 + 4

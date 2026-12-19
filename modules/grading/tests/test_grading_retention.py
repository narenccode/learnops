"""The retention command's usage and settings errors, before any database (PRD OPS-05; design §6.3).
Its deletions are tested on PostgreSQL in test_grading_retention_postgres.py."""

from __future__ import annotations

import io
from typing import Any

import pytest

from grading.retention import EXIT_ERROR, main

URL = {"GRADING_DATABASE_URL": "postgresql://grading:CHANGE_ME@db.invalid/learnops"}


def run(argv: list[str], env: dict[str, str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()

    def no_connection(url: str) -> Any:
        raise AssertionError("no database should be opened")

    code = main(argv, environ=env, connect=no_connection, out=out, err=err)
    return code, out.getvalue(), err.getvalue()


@pytest.mark.parametrize(
    ("argv", "env", "says"),
    [
        (["--dry-run", "--check"], URL, "cannot be used together"),
        (["--apply"], URL, "python -m grading.retention [--dry-run | --check]"),
        ([], {}, "GRADING_DATABASE_URL"),
        ([], {**URL, "GRADING_RETENTION_DAYS": "0"}, "GRADING_RETENTION_DAYS"),
        ([], {**URL, "GRADING_RETENTION_DAYS": "30 days"}, "GRADING_RETENTION_DAYS"),
    ],
    ids=["both modes", "unknown option", "no database", "zero days", "not a number"],
)
def test_a_wrong_call_or_setting_stops_before_the_database(
    argv: list[str], env: dict[str, str], says: str
) -> None:
    code, out, err = run(argv, env)
    assert (code, out) == (EXIT_ERROR, "") and says in err
    assert "CHANGE_ME" not in err  # the address is never shown

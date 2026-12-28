"""`python -m grading write` without a database: the refusals made before anything is read (design §6.2)."""

from __future__ import annotations

import io
from typing import Any

from test_fetch_cli import ENV

from grading.cli import main as grading_main


class NoMoodle:
    def call(self, *args: Any) -> Any:
        raise AssertionError("Moodle must not be contacted")


def never_connect(url: str) -> Any:
    raise AssertionError("the database must not be contacted")


def grading_write(
    *args: str, env: dict[str, str] | None = None
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = grading_main(
        ["write", "--site", "moodle53", "--course-shortname", "DEMO", *args],
        environ=ENV if env is None else env,
        transport=NoMoodle,
        connect=never_connect,
        out=out,
        err=err,
    )
    return code, out.getvalue(), err.getvalue()


def test_write_without_approved_only_is_refused_before_anything_is_read() -> None:
    for mode in ((), ("--dry-run",), ("--check",)):
        code, out, err = grading_write(*mode)
        assert code == 2 and out == "" and "--approved-only" in err


def test_write_without_a_database_is_exit_2_and_reads_nothing() -> None:
    code, _, err = grading_write("--approved-only")
    assert code == 2 and "GRADING_DATABASE_URL" in err


def test_write_takes_both_modes_at_once_as_a_usage_error() -> None:
    code, _, err = grading_write("--approved-only", "--dry-run", "--check")
    assert code == 2 and err


def test_write_reads_approved_only_from_its_config_file(tmp_path: Any) -> None:
    config = tmp_path / "write.yaml"
    config.write_text(
        "site: moodle53\ncourse-shortname: DEMO\napproved-only: true\n", "utf-8"
    )
    out, err = io.StringIO(), io.StringIO()
    code = grading_main(
        ["write", "--config", str(config)],
        environ=ENV,
        transport=NoMoodle,
        connect=never_connect,
        out=out,
        err=err,
    )
    assert (
        code == 2 and "GRADING_DATABASE_URL" in err.getvalue()
    )  # past the --approved-only check


def test_the_fetch_config_does_not_take_approved_only(tmp_path: Any) -> None:
    config = tmp_path / "fetch.yaml"
    config.write_text(
        "site: moodle53\ncourse-shortname: DEMO\napproved-only: true\n", "utf-8"
    )
    out, err = io.StringIO(), io.StringIO()
    code = grading_main(
        ["fetch", "--config", str(config), "--check"], environ=ENV, out=out, err=err
    )
    assert code == 2 and err.getvalue()

"""`studio build`: build a course package folder or zip into a `.mbz` file (PRD FR-S-11, OPS-05).

Only the B8.2 sample course, the B8.3 planted-error packages and small files made here: test data, no real
course content. The command reads the package and writes at most one new file, the one named with `--output`.
"""

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from test_backup_build import NOW, make_package
from test_studio_cli import MODULE, PLANTED, REPO, SAMPLE, digest, zipped

from studio import cli, cli_builds, messages
from studio.backup import build_mbz


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clock goes into the file, so the same package must give the same bytes at the same time."""
    monkeypatch.setattr(cli, "_now", lambda: NOW)
    monkeypatch.delenv("STUDIO_BUILD_TIMEZONE", raising=False)
    monkeypatch.delenv("STUDIO_PROTECTED_IDNUMBERS", raising=False)


@pytest.fixture(autouse=True)
def fake_record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """These tests are about the file the command writes. The record needs PostgreSQL and is tested in
    test_studio_build_record_sql.py; here the store holds whatever the library built."""
    built: list[bytes] = []
    version = cli_builds.StoredVersion(uuid4(), uuid4(), "sample", 1, "p.zip", "0" * 64)

    def build(*arguments: Any, **options: Any) -> bytes:
        built.append(build_mbz(*arguments, **options))
        return built[-1]

    class Store:
        def get_file(self, key: str, destination: Path) -> None:
            destination.write_bytes(built[-1])

    @contextmanager
    def studio_store(settings: object) -> Iterator[tuple[None, Store]]:
        yield None, Store()

    monkeypatch.setenv("STUDIO_DATABASE_URL", "postgresql://unused@127.0.0.1/unused")
    monkeypatch.setenv("STUDIO_STORAGE_ROOT", str(tmp_path / "store"))
    monkeypatch.setattr(cli, "build_mbz", build)
    monkeypatch.setattr(cli, "_studio_store", studio_store)
    monkeypatch.setattr(cli_builds, "find_versions", lambda *a: [version])
    monkeypatch.setattr(cli_builds, "current_build", lambda *a: None)
    monkeypatch.setattr(
        cli_builds,
        "build_and_record",
        lambda *a, **k: cli_builds.Outcome(uuid4(), "b.mbz", "0" * 64, []),
    )


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    code = cli.main(["build", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# -- the result ---------------------------------------------------------------------------------


def test_a_clean_folder_builds_the_same_file_as_the_library(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "sample.mbz"
    code, out, err = run(capsys, str(SAMPLE), "--mode", "full", "--output", str(target))
    assert code == 0
    assert err == ""
    assert target.read_bytes() == build_mbz(SAMPLE, now=NOW)
    assert "Package: b8-2-sample-course" in out
    assert "Result: built" in out
    assert "SHA-256" in out
    # A built file is not a restored file, and the output must never be read as one.
    assert messages.CLI_BUILD_NOT_RESTORED in out


def test_a_zip_builds_the_same_file_as_the_folder(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from_folder = tmp_path / "folder.mbz"
    from_zip = tmp_path / "zip.mbz"
    run(capsys, str(SAMPLE), "--mode", "full", "--output", str(from_folder))
    code, _, _ = run(
        capsys,
        str(zipped(tmp_path, SAMPLE)),
        "--mode",
        "full",
        "--output",
        str(from_zip),
    )
    assert code == 0
    assert from_zip.read_bytes() == from_folder.read_bytes()


def test_the_mode_defaults_to_full(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "default.mbz"
    code, _, _ = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 0
    assert target.read_bytes() == build_mbz(SAMPLE, now=NOW)


@pytest.mark.parametrize(
    ("name", "fragment"),
    [
        ("duplicate-id", "already used"),
        ("missing-body", "weeks/02-task.md"),
        ("invalid-mode", "'everything' is not one of"),
        ("protected-id", "'final-project' is a protected idnumber"),
    ],
)
def test_each_planted_error_exits_1_says_what_to_do_and_writes_no_file(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, name: str, fragment: str
) -> None:
    target = tmp_path / "bad.mbz"
    code, out, _ = run(capsys, str(PLANTED / name / "package"), "--output", str(target))
    assert code == 1
    assert fragment in out
    assert "What to do:" in out
    assert "Result: not built" in out
    assert not target.exists()


def test_a_package_that_names_another_mode_than_the_one_asked_for_is_not_built(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "package"
    folder.mkdir()
    for path in SAMPLE.rglob("*"):
        target_path = folder / path.relative_to(SAMPLE)
        if path.is_dir():
            target_path.mkdir(parents=True, exist_ok=True)
        else:
            target_path.write_bytes(path.read_bytes())
    course = folder / "course.yaml"
    course.write_text(
        course.read_text(encoding="utf-8").replace(
            "mode: full", "mode: sections-only", 1
        ),
        encoding="utf-8",
        newline="\n",
    )
    target = tmp_path / "wrong.mbz"
    code, _, _ = run(capsys, str(folder), "--output", str(target))
    assert code == 1
    assert not target.exists()


# -- --dry-run and --check ------------------------------------------------------------------------


def test_dry_run_says_what_would_be_written_and_writes_nothing(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "dry.mbz"
    before = digest(SAMPLE)
    code, out, _ = run(capsys, str(SAMPLE), "--output", str(target), "--dry-run")
    assert code == 0
    assert messages.CLI_BUILD_DRY_RUN in out
    assert (
        "Section 4: Week 1" in out
    )  # the sample's weeks start at 4: the template keeps 1 to 3
    assert "wk-01-guide" in out
    assert str(target) in out
    assert not target.exists()
    assert digest(SAMPLE) == before


def test_dry_run_needs_no_output_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, str(SAMPLE), "--dry-run")
    assert code == 0
    assert "Section 4: Week 1" in out
    assert messages.CLI_BUILD_NO_OUTPUT_YET in out


def test_check_exits_0_for_a_package_that_would_build_and_writes_nothing(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "check.mbz"
    code, out, _ = run(capsys, str(SAMPLE), "--output", str(target), "--check")
    assert code == 0
    assert messages.CLI_BUILD_RESULT_WOULD_BUILD in out
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []


def test_check_exits_1_for_a_package_that_would_not_build(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, _ = run(capsys, str(PLANTED / "duplicate-id" / "package"), "--check")
    assert code == 1
    assert "already used" in out
    assert list(tmp_path.iterdir()) == []


def test_dry_run_and_check_together_are_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, err = run(capsys, str(SAMPLE), "--dry-run", "--check")
    assert code == 2
    assert out == ""
    assert err.strip() == messages.CLI_DRY_RUN_AND_CHECK


# -- the output file ------------------------------------------------------------------------------


def test_a_real_run_needs_an_output_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, err = run(capsys, str(SAMPLE))
    assert code == 2
    assert out == ""
    assert err.strip() == messages.CLI_BUILD_NEEDS_OUTPUT


def test_an_existing_file_is_never_replaced(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "taken.mbz"
    target.write_bytes(b"someone's file")
    code, _, err = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 2
    assert "taken.mbz" in err
    assert "never replaces" in err
    assert target.read_bytes() == b"someone's file"


@pytest.mark.parametrize("option", ["--dry-run", "--check"])
def test_a_dry_run_and_a_check_refuse_an_output_a_real_run_would_refuse(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, option: str
) -> None:
    target = tmp_path / "taken.mbz"
    target.write_bytes(b"someone's file")
    code, out, err = run(capsys, str(SAMPLE), "--output", str(target), option)
    assert code == 2
    assert out == ""
    assert "never replaces" in err
    assert target.read_bytes() == b"someone's file"


def test_a_file_made_after_the_check_is_still_not_replaced(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Someone else makes the file between the check and the write: the write itself must refuse."""
    target = tmp_path / "raced.mbz"
    target.write_bytes(b"made in the meantime")
    monkeypatch.setattr(cli, "_check_output_place", lambda _output: None)
    code, _, err = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 2
    assert "never replaces" in err
    assert target.read_bytes() == b"made in the meantime"


def test_an_output_in_a_folder_that_does_not_exist_is_refused_and_creates_nothing(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "missing" / "out.mbz"
    code, _, err = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 2
    assert "does not exist" in err
    assert not (tmp_path / "missing").exists()


def test_a_failed_write_leaves_no_partial_file(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "partial.mbz"

    def failing(_path: Path, _data: bytes) -> None:
        # What a full disk does: some bytes are written, then the call fails.
        target.write_bytes(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(cli, "_write_new", failing)
    code, _, err = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 2
    assert "nothing was kept" in err
    assert not target.exists()


def test_the_package_is_not_changed(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    before = digest(SAMPLE)
    run(capsys, str(SAMPLE), "--output", str(tmp_path / "out.mbz"))
    assert digest(SAMPLE) == before


# -- the mode and the options not offered yet --------------------------------------------------------


def test_sections_only_is_refused_until_the_harness_has_proved_it(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "s.mbz"
    code, out, err = run(
        capsys, str(SAMPLE), "--mode", "sections-only", "--output", str(target)
    )
    assert code == 2
    assert out == ""
    assert err.strip() == messages.CLI_BUILD_MODE_NOT_YET
    assert not target.exists()


def test_an_unknown_mode_exits_2_with_the_usage(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, _, err = run(capsys, str(SAMPLE), "--mode", "half", "--dry-run")
    assert code == 2
    assert err.strip() == messages.CLI_USAGE
    assert "half" not in err


def test_the_config_file_gives_check_and_output(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Decision 0020: the keys of the file are the option names, and a flag beats the file."""
    target = tmp_path / "from-config.mbz"
    config = tmp_path / "studio.yaml"
    config.write_text(f"output: '{target.as_posix()}'\ncheck: true\n", encoding="utf-8")
    code, _, _ = run(capsys, str(SAMPLE), "--config", str(config))
    assert code == 0
    assert not target.exists()
    config.write_text(f"output: '{target.as_posix()}'\n", encoding="utf-8")
    code, _, _ = run(capsys, str(SAMPLE), "--config", str(config))
    assert code == 0
    assert target.is_file()


def test_a_key_build_does_not_read_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    config = tmp_path / "studio.yaml"
    config.write_text("mode: full\n", encoding="utf-8")
    code, _, err = run(capsys, str(SAMPLE), "--check", "--config", str(config))
    assert code == 2
    assert "dry-run, check, output" in err


def test_a_missing_path_exits_2_with_what_to_do(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, _, err = run(capsys, str(tmp_path / "nope"), "--check")
    assert code == 2
    assert "Check the path" in err


def test_a_file_that_is_not_a_zip_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    not_a_zip = tmp_path / "x.zip"
    not_a_zip.write_bytes(b"this is not a zip")
    target = tmp_path / "x.mbz"
    code, _, _ = run(capsys, str(not_a_zip), "--output", str(target))
    assert code == 2
    assert not target.exists()


# -- the settings ------------------------------------------------------------------------------


def test_the_build_time_zone_is_read_from_the_environment(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def edit(document: dict) -> None:
        # Only a start date depends on the zone: it is a midnight in it.
        document["sections"][0]["unlock"] = {"after": None, "start_date": "2026-12-19"}

    package = make_package(tmp_path, edit)
    monkeypatch.setenv("STUDIO_BUILD_TIMEZONE", "Asia/Kolkata")
    target = tmp_path / "kolkata.mbz"
    code, _, _ = run(capsys, str(package), "--output", str(target))
    assert code == 0
    assert target.read_bytes() == build_mbz(package, now=NOW, timezone="Asia/Kolkata")
    assert target.read_bytes() != build_mbz(package, now=NOW, timezone="UTC")


def test_a_bad_time_zone_exits_2_naming_the_variable(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STUDIO_BUILD_TIMEZONE", "Not/AZone")
    target = tmp_path / "bad.mbz"
    code, _, err = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 2
    assert "STUDIO_BUILD_TIMEZONE" in err
    assert not target.exists()


def test_protected_idnumbers_from_the_environment_are_applied(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STUDIO_PROTECTED_IDNUMBERS", "wk-02-guide")
    target = tmp_path / "protected.mbz"
    code, out, _ = run(capsys, str(SAMPLE), "--output", str(target))
    assert code == 1
    assert "wk-02-guide" in out
    assert not target.exists()


# -- as a process ---------------------------------------------------------------------------------


def test_python_m_studio_build_runs_as_a_process(tmp_path: Path) -> None:
    """A check, so that the process needs no database."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "studio",
            "build",
            str(SAMPLE),
            "--check",
        ],
        cwd=MODULE,
        env={
            **env,
            "PYTHONPATH": os.pathsep.join([str(MODULE), str(REPO / "libs")]),
        },
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert messages.CLI_BUILD_STORED_UNKNOWN in result.stdout

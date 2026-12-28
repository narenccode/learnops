"""`studio validate`: check a course package folder or zip (PRD FR-S-11, OPS-05; Studio design CLI table).

Only the B8.2 sample course, the B8.3 planted-error packages and small files made here: test data, no real
course content. The command is read-only, so most tests also check that nothing was written.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

from studio import cli, messages
from studio.package_zip import export_zip

REPO = Path(__file__).resolve().parents[3]
MODULE = REPO / "modules" / "studio"
SAMPLE = REPO / "testdata/b8-2-sample-course/package"
PLANTED = REPO / "testdata/b8-3-planted-errors"


def digest(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    code = cli.main(["validate", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def zipped(tmp_path: Path, folder: Path, name: str = "package.zip") -> Path:
    archive = tmp_path / name
    export_zip(folder, archive)
    return archive


def make_zip(tmp_path: Path, entries: dict[str, bytes], name: str = "bad.zip") -> Path:
    archive = tmp_path / name
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for entry, data in entries.items():
            info = zipfile.ZipInfo(entry)
            info.filename = entry
            info.compress_type = zipfile.ZIP_DEFLATED
            handle.writestr(info, data)
    return archive


# -- the result ---------------------------------------------------------------------------------


def test_a_clean_folder_exits_0_and_says_what_was_not_checked(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, err = run(capsys, str(SAMPLE))
    assert code == 0
    assert err == ""
    assert "Package: b8-2-sample-course" in out
    assert "no B1 errors" in out
    # A clean result must never be read as "everything was checked".
    assert messages.CLI_RULES_NOT_RUN in out
    assert "Not checked: graded points across the course sum to total_points" in out


@pytest.mark.parametrize(
    ("name", "fragment"),
    [
        ("duplicate-id", "already used"),
        ("missing-body", "weeks/02-task.md"),
        ("invalid-mode", "'everything' is not one of"),
        ("protected-id", "'final-project' is a protected idnumber"),
    ],
)
def test_each_planted_b1_error_exits_1_and_says_what_to_do(
    capsys: pytest.CaptureFixture[str], name: str, fragment: str
) -> None:
    code, out, _ = run(capsys, str(PLANTED / name / "package"))
    assert code == 1
    assert fragment in out
    assert "What to do:" in out
    assert "1 B1 error found" in out
    assert messages.CLI_RULES_NOT_RUN in out


def test_a_folder_without_course_yaml_is_a_b1_error_not_a_crash(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, _ = run(capsys, str(tmp_path))
    assert code == 1
    assert "course.yaml" in out


def test_a_zip_gives_the_same_errors_as_the_folder(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = PLANTED / "duplicate-id" / "package"
    _, from_folder, _ = run(capsys, str(folder))
    _, from_zip, _ = run(capsys, str(zipped(tmp_path, folder)))
    code, again, _ = run(capsys, str(zipped(tmp_path, folder, "again.zip")))

    def errors(text: str) -> list[str]:
        return [line for line in text.splitlines() if line.startswith("Error ")]

    assert code == 1
    assert errors(from_zip) == errors(from_folder) != []
    assert again == from_zip or errors(again) == errors(from_zip)


def test_a_clean_zip_exits_0(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out, _ = run(capsys, str(zipped(tmp_path, SAMPLE)))
    assert code == 0
    assert "no B1 errors" in out


def test_a_package_that_crashes_the_checker_exits_2_not_1(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    # Exit 1 means "the package has problems". A crash must never look like that (OPS-05).
    folder = tmp_path / "deep"
    folder.mkdir()
    (folder / "course.yaml").write_text("[" * 100_000, encoding="utf-8")
    code, out, err = run(capsys, str(folder))
    assert (code, out) == (2, "")
    assert err.strip() == messages.CLI_UNEXPECTED.format(error="RecursionError")
    assert "Traceback" not in err


# -- read-only (OPS-05) -------------------------------------------------------------------------


def test_the_command_writes_nothing_for_a_folder_or_a_zip(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    temp = tmp_path / "temp"
    temp.mkdir()
    archive = zipped(tmp_path, SAMPLE)
    monkeypatch.chdir(work)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    before = digest(SAMPLE)
    for source in (SAMPLE, archive):
        run(capsys, str(source))
    assert digest(SAMPLE) == before
    assert list(work.iterdir()) == []
    assert list(temp.iterdir()) == []  # the unpacked copy of the zip is gone


def test_dry_run_and_check_give_the_same_result_as_a_plain_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = str(PLANTED / "missing-body" / "package")
    plain = run(capsys, folder)
    dry = run(capsys, folder, "--dry-run")
    check = run(capsys, folder, "--check")
    assert plain[0] == dry[0] == check[0] == 1
    assert messages.CLI_DRY_RUN in dry[1]
    assert dry[1].replace(messages.CLI_DRY_RUN + "\n", "") == plain[1]
    assert check[1] == plain[1]


def test_dry_run_and_check_together_are_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, err = run(capsys, str(SAMPLE), "--dry-run", "--check")
    assert code == 2
    assert out == ""
    assert err.strip() == messages.CLI_DRY_RUN_AND_CHECK


# -- input that cannot be read: exit 2 ----------------------------------------------------------


def test_a_missing_path_exits_2_with_what_to_do(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    missing = tmp_path / "nothing-here"
    code, out, err = run(capsys, str(missing))
    assert (code, out) == (2, "")
    assert err.strip() == messages.CLI_NO_SUCH_PATH.format(
        path=cli.safe_text(str(missing))
    )


def test_a_file_that_is_not_a_zip_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("not a package", encoding="utf-8")
    code, out, err = run(capsys, str(notes))
    assert (code, out) == (2, "")
    assert err.strip() == messages.ZIP_NOT_A_ZIP


def test_no_refusal_of_a_zip_tells_a_terminal_user_to_upload(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    # The texts come from `package_zip`, which the web upload shares: they must fit a terminal too,
    # where nothing is uploaded.
    for name in dir(messages):
        if name.startswith("ZIP_"):
            assert "upload" not in getattr(messages, name).lower(), name
    notes = tmp_path / "notes.txt"
    notes.write_text("not a package", encoding="utf-8")
    broken = tmp_path / "broken.zip"
    broken.write_bytes(
        make_zip(tmp_path, {"course.yaml": b"x" * 2000}).read_bytes()[:-30]
    )
    for path in (
        notes,
        broken,
        make_zip(tmp_path, {f"f{i}.txt": b"" for i in range(5001)}, "many.zip"),
    ):
        code, out, err = run(capsys, str(path))
        assert (code, out) == (2, "")
        assert err.strip() and "upload" not in err.lower(), path.name


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        ({"../evil.txt": b"x", "course.yaml": b"x"}, messages.ZIP_UNSAFE[:30]),
        ({f"f{i}.txt": b"" for i in range(5001)}, "more than 5000 files"),
        ({"a.txt": b"x"}, messages.ZIP_NO_COURSE[:40]),
    ],
)
def test_a_refused_zip_exits_2_and_leaves_nothing_behind(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    entries: dict[str, bytes],
    message: str,
) -> None:
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    code, out, err = run(capsys, str(make_zip(tmp_path, entries)))
    assert (code, out) == (2, "")
    assert message in err
    assert list(temp.iterdir()) == []


def test_an_unknown_option_exits_2_and_is_never_repeated(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # An argument can hold a secret, so its text is not echoed (OPS-04).
    code = None
    try:
        code = cli.main(["validate", str(SAMPLE), "--token=do-not-print"])
    except SystemExit as stop:
        code = stop.code
    captured = capsys.readouterr()
    assert code == 2
    assert "do-not-print" not in captured.out + captured.err
    assert messages.CLI_USAGE in captured.err


def _config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "studio.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_config_file_turns_options_on(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Decision 0020: the keys of the file are the option names."""
    plain = cli.main(["validate", str(SAMPLE)]), capsys.readouterr().out
    said = cli.main(["validate", str(SAMPLE), "--dry-run"]), capsys.readouterr().out
    from_file = cli.main(
        ["validate", str(SAMPLE), "--config", _config(tmp_path, "dry-run: true")]
    )
    assert (from_file, capsys.readouterr().out) == said != plain


def test_an_empty_config_file_changes_nothing(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert cli.main(["validate", str(SAMPLE), "--config", _config(tmp_path, "")]) == 0


def test_dry_run_and_check_together_from_any_source_are_refused(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    config = _config(tmp_path, "check: true")
    assert cli.main(["validate", str(SAMPLE), "--dry-run", "--config", config]) == 2
    assert capsys.readouterr().err.strip() == messages.CLI_DRY_RUN_AND_CHECK


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("dryrun: true", "dryrun"),
        ("check: perhaps", "check"),
        ("- check", "studio.yaml"),
        ("check: [", "studio.yaml"),
        ("#" * 70_000, "studio.yaml"),
    ],
    ids=["unknown key", "wrong type", "not a mapping", "broken YAML", "too long"],
)
def test_a_bad_config_file_exits_2_and_says_what_to_write(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, text: str, said: str
) -> None:
    code = cli.main(["validate", str(SAMPLE), "--config", _config(tmp_path, text)])
    err = capsys.readouterr().err
    assert code == 2
    assert said in err
    assert "dry-run, check" in err


def test_a_missing_config_file_exits_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code = cli.main(["validate", str(SAMPLE), "--config", str(tmp_path / "none.yaml")])
    assert code == 2
    assert "none.yaml" in capsys.readouterr().err


def test_record_restore_takes_its_options_from_the_file(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    config = _config(tmp_path, "undo: true\nbuild-id: not-a-build\n")
    assert cli.main(["record-restore", "--config", config]) == 2
    assert capsys.readouterr().err.strip() == messages.CLI_RESTORE_BAD_BUILD_ID


def test_no_package_given_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    code = None
    try:
        code = cli.main(["validate"])
    except SystemExit as stop:
        code = stop.code
    assert code == 2
    assert messages.CLI_USAGE in capsys.readouterr().err


# -- site settings (B1.4) -----------------------------------------------------------------------


def test_protected_idnumbers_from_the_environment_are_applied(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(capsys, str(SAMPLE))[0] == 0
    monkeypatch.setenv("STUDIO_PROTECTED_IDNUMBERS", " wk-01-guide , other-id ,")
    code, out, _ = run(capsys, str(SAMPLE))
    assert code == 1
    assert "'wk-01-guide' is a protected idnumber" in out


def test_a_bad_protected_idnumber_setting_exits_2_naming_the_variable(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STUDIO_PROTECTED_IDNUMBERS", "Not A Valid Id")
    code, out, err = run(capsys, str(SAMPLE))
    assert (code, out) == (2, "")
    assert "STUDIO_PROTECTED_IDNUMBERS" in err


# -- what is printed ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        ("plain text", "plain text"),
        ("red \x1b[31m text", "red \\x1b[31m text"),
        ("a‮b", "a\\u202eb"),
        ("line break", "line\\u2028break"),
        ("zero​width", "zero\\u200bwidth"),
        ("c1\x9bcontrol", "c1\\x9bcontrol"),
        ("a\nb\rc\td", "a\\nb\\rc\\td"),
        ("क्\u200dष", "क्\u200dष"),  # a joiner is part of how the word is spelled
        ("पाठ्यक्रम", "पाठ्यक्रम"),
    ],
)
def test_course_text_is_escaped_so_it_cannot_rewrite_the_screen(
    raw: str, shown: str
) -> None:
    assert cli.safe_text(raw) == shown


def test_a_hostile_folder_name_is_escaped_in_the_output(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    folder = tmp_path / "course\x1b[2Jfake‮"
    try:
        shutil.copytree(SAMPLE, folder)
    except (
        OSError
    ):  # Windows cannot hold this name; the unit test above covers the escape
        pytest.skip("this file system refuses the folder name")
    code, out, _ = run(capsys, str(folder))
    assert code == 0
    assert "\x1b" not in out and "‮" not in out


def test_the_output_is_utf8_even_when_the_console_is_not(tmp_path: Path) -> None:
    folder = tmp_path / "पाठ्यक्रम"
    shutil.copytree(SAMPLE, folder)
    result = subprocess.run(
        [sys.executable, "-m", "studio", "validate", str(folder)],
        cwd=MODULE,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(MODULE), str(REPO / "libs")]),
            "PYTHONIOENCODING": "cp1252",
        },
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert "Package: पाठ्यक्रम" in result.stdout.decode("utf-8")


def test_python_m_studio_validate_runs_as_a_process() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "studio",
            "validate",
            str(PLANTED / "missing-body" / "package"),
        ],
        cwd=MODULE,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(MODULE), str(REPO / "libs")]),
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 1
    assert "weeks/02-task.md" in result.stdout
    assert result.stderr == ""

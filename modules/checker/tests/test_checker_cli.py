"""The `checker` command line skeleton (PRD OPS-05; checker design §6.2 and §6.3).

Only `diff` is built (its tests are in test_compare.py). These tests pin what the command line promises: the commands and options
exist, `--dry-run` changes nothing, an unbuilt command never reports success (exit 2), and the
`--config` file follows decision 0020.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from checker.cli import main

REPO_ROOT = Path(__file__).resolve().parents[3]

COMMANDS = [
    ["check", "course-folder"],
    ["diff", "a.json", "b.json"],
]


# `check`, `diff`, `roles` and `runs delete` are built (their own tests); these still answer "not built".
UNBUILT = [
    argv for argv in COMMANDS if argv[0] not in ("check", "diff", "roles", "runs")
]


def _config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "checker.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("argv", UNBUILT)
def test_dry_run_says_what_would_happen_and_changes_nothing(
    argv: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    assert main([*argv, "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert out.startswith("Dry run:")
    assert ("not built yet" in out) == (argv[0] != "diff")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("argv", UNBUILT)
@pytest.mark.parametrize("mode", [[], ["--check"]])
def test_an_unbuilt_command_never_reports_success(
    argv: list[str],
    mode: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    assert main([*argv, *mode]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "not built yet" in captured.err
    assert "nothing was checked or changed" in captured.err
    assert list(tmp_path.iterdir()) == []


def test_dry_run_names_the_inputs(capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["check", "my-course", "--reference-model", "ref.json"]

    assert main([*argv, "--as-of", "2026-12-03", "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "my-course" in out
    assert "ref.json" in out
    assert "2026-12-03" in out


@pytest.mark.parametrize(
    ("argv", "missing"),
    [
        (["check"], "input"),
        (["diff", "a.json"], "model-b"),
        (["runs", "delete"], "run-id"),
        (["roles"], "expectations"),
    ],
)
def test_a_missing_value_is_named(
    argv: list[str], missing: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([*argv, "--dry-run"]) == 2
    assert missing in capsys.readouterr().err


@pytest.mark.parametrize("value", ["03-12-2026", "20261203", "2026-02-30", ""])
def test_a_bad_as_of_date_is_refused(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check", "course", "--as-of", value, "--dry-run"]) == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_dry_run_and_check_together_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["integration", "--dry-run", "--check"]) == 2
    from_config = _config(tmp_path, "check: true\n")
    assert main(["integration", "--dry-run", "--config", from_config]) == 2
    assert capsys.readouterr().err.count("cannot be used together") == 2


def test_config_supplies_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # An unquoted YAML date is a date object, not text; it must still be accepted.
    config = _config(tmp_path, "input: from-config\nas-of: 2026-12-03\ndry-run: true\n")

    assert main(["check", "--config", config]) == 0

    out = capsys.readouterr().out
    assert "from-config" in out
    assert "2026-12-03" in out


def test_the_command_line_wins_over_the_config_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path, "input: from-config\n")

    assert main(["check", "from-flag", "--config", config, "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "from-flag" in out
    assert "from-config" not in out


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("token: abc\n", "unknown key"),
        ("dry-run: sometimes\n", "true or false"),
        ("input: 5\n", "must be text"),
        ("as-of: 2026-12-03 10:00:00\n", "YYYY-MM-DD"),
        ("as-of: 2026-02-30\n", "could not be read"),
        ("- input\n", "mapping"),
    ],
)
def test_a_bad_config_file_is_refused(
    text: str, expected: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check", "course", "--config", _config(tmp_path, text)]) == 2
    assert expected in capsys.readouterr().err


def test_a_config_key_of_another_command_is_unknown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["integration", "--config", _config(tmp_path, "input: course\n")]) == 2
    assert "unknown key" in capsys.readouterr().err


@pytest.mark.parametrize("text", ["input: [secret-looking-value\n", None])
def test_an_unreadable_config_file_does_not_echo_its_content(
    text: str | None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = str(tmp_path / "absent.yaml") if text is None else _config(tmp_path, text)

    assert main(["integration", "--config", config]) == 2

    err = capsys.readouterr().err
    assert "could not be read" in err
    assert "secret-looking-value" not in err


def test_options_cannot_be_abbreviated() -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["integration", "--dry"])
    assert stopped.value.code == 2


def test_runs_as_a_module_from_the_repository_root() -> None:
    """The README command, run as a user runs it."""
    done = subprocess.run(
        [sys.executable, "-m", "checker", "integration", "--dry-run"],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONPATH": "modules/checker"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("Dry run:")


# --- review of #299: nothing may look like "problems found" (exit 1) or echo the file -------


@pytest.mark.parametrize(
    "text",
    [
        "dry-run: !!bool s3cretvalue",
        "dry-run: !!timestamp s3cretvalue",
        "dry-run: !!int ''",
        "as-of: !!float s3cretvalue",
        "[" * 5000,
    ],
    ids=["bool", "timestamp", "int", "float", "deeply-nested"],
)
def test_any_parser_error_is_exit_2_without_the_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    config = _config(tmp_path, text)
    assert main(["check", "x", "--config", str(config)]) == 2
    shown = capsys.readouterr()
    assert shown.out == ""
    assert "could not be read" in shown.err
    assert "s3cretvalue" not in shown.err


def test_an_unexpected_error_is_exit_2_and_named_by_class_only(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise KeyError("s3cretvalue")

    monkeypatch.setattr("checker.cli.settings_for", broken)
    assert main(["check", "x"]) == 2
    shown = capsys.readouterr().err
    assert "KeyError" in shown
    assert "s3cretvalue" not in shown


def test_a_repeated_config_key_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path, "input: first\ninput: second\n")
    assert main(["check", "--config", str(config), "--dry-run"]) == 2
    assert "repeats the key input" in capsys.readouterr().err


@pytest.mark.parametrize(
    "arguments,config_text",
    [
        (["integration", "--undo", ""], None),
        (["integration"], "undo: ''\n"),
        (["check", "x", "--reference-model", ""], None),
    ],
)
def test_an_empty_value_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    config_text: str | None,
) -> None:
    if config_text is not None:
        arguments = [*arguments, "--config", str(_config(tmp_path, config_text))]
    assert main([*arguments, "--dry-run"]) == 2
    assert "is empty" in capsys.readouterr().err


def test_a_path_the_console_cannot_show_does_not_crash() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "checker", "check", "पाठ", "--dry-run"],
        cwd=REPO_ROOT,
        env={
            **os.environ,
            "PYTHONPATH": "modules/checker",
            "PYTHONIOENCODING": "cp1252",
        },
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(b"Dry run:")


def test_the_command_starts_from_the_shallow_layout_of_the_image() -> None:
    from checker.config import repository_root

    assert repository_root("/app/checker/accounts.py").name == "app"
    assert (repository_root(__file__) / "modules" / "checker").is_dir()

"""The sandbox file-check helper (FR-G-02; grading design 9.2.2 step 5; PRD B1.3 and C3.5).

Fictional files only, and the shared README vectors every reader of B1.3 must agree with.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from grading.sandbox import file_check_helper
from grading.sandbox.file_check_helper import (
    MAX_README_BYTES,
    check_readme_sections,
    check_repo_file,
    readme_excerpt,
)

VECTORS = (
    Path(__file__).parents[3] / "contracts" / "test-vectors" / "submission.v1.json"
)
# An "invalid" case is a bad marking-table cell: the table parser refuses it before any check runs
# (libs/contracts, test_check_cell_parser.py), so it never reaches this helper.
README_CASES: list[dict[str, Any]] = [
    case
    for case in json.loads(VECTORS.read_text(encoding="utf-8"))["readme_cases"]
    if case["expected"]["result"] != "invalid"
]


def _write(root: Path, name: str, content: bytes | str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode() if isinstance(content, str) else content)


def _link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this account cannot create symbolic links")


@pytest.mark.parametrize(
    "case", README_CASES, ids=[case["id"] for case in README_CASES]
)
def test_shared_readme_vectors(case: dict[str, Any], tmp_path: Path) -> None:
    for file in case["files"]:
        _write(tmp_path, file["name"], file["text"])
    name, _, argument = case["check"].partition(":")

    result = check_readme_sections(tmp_path, argument)

    assert name == "readme_sections"
    assert result.result == case["expected"]["result"]
    assert list(result.missing) == case["expected"].get("missing", [])


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("README.md", "pass"),
        ("src/app.py", "pass"),
        ("missing.txt", "fail"),
        ("src", "fail"),
    ],
)
def test_repo_file_passes_only_for_a_file(
    tmp_path: Path, path: str, expected: str
) -> None:
    _write(tmp_path, "README.md", "# A")
    _write(tmp_path, "src/app.py", "print()")

    assert check_repo_file(tmp_path, path).result == expected


@pytest.mark.parametrize(
    "path",
    [
        "",
        "../secret",
        "src/../../secret",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "a\\..\\b",
        "a\x00b",
    ],
)
def test_repo_file_refuses_paths_that_could_leave_the_folder(
    tmp_path: Path, path: str
) -> None:
    result = check_repo_file(tmp_path, path)

    assert (result.result, result.reason) == ("error", "path_not_allowed")


@pytest.mark.parametrize("path", ["file-link", "folder-link/secret.txt"])
def test_a_symlink_out_of_the_folder_is_refused(tmp_path: Path, path: str) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    _write(tmp_path, "outside/secret.txt", "not yours")
    _link(root / "file-link", tmp_path / "outside" / "secret.txt")
    _link(root / "folder-link", tmp_path / "outside")

    result = check_repo_file(root, path)

    assert (result.result, result.reason) == ("error", "path_not_allowed")


def test_a_readme_that_links_outside_is_not_read(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    _write(tmp_path, "secret.md", "# Setup\nnot yours")
    _link(root / "README.md", tmp_path / "secret.md")

    result = check_readme_sections(root, "Setup")

    assert (result.result, result.reason) == ("error", "readme_unreadable")
    assert readme_excerpt(root) is None


@pytest.mark.parametrize(
    "content",
    [b"# Setup\n\xff\xfe", b"# Setup\n" + b"x" * MAX_README_BYTES],
    ids=["not-utf-8", "too-large"],
)
def test_a_readme_that_cannot_be_read_is_an_error(
    tmp_path: Path, content: bytes
) -> None:
    _write(tmp_path, "README.md", content)

    result = check_readme_sections(tmp_path, "Setup")

    assert (result.result, result.reason) == ("error", "readme_unreadable")
    assert readme_excerpt(tmp_path) is None


def test_the_excerpt_says_when_it_is_cut(tmp_path: Path) -> None:
    _write(tmp_path, "README.md", "﻿abcdef")

    whole = readme_excerpt(tmp_path)
    cut = readme_excerpt(tmp_path, max_chars=3)

    assert whole is not None and (whole.text, whole.truncated) == ("abcdef", False)
    assert cut is not None and (cut.text, cut.truncated) == ("abc", True)


def test_no_readme_means_no_excerpt(tmp_path: Path) -> None:
    assert readme_excerpt(tmp_path) is None


def test_the_command_prints_one_json_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "README.md", "# Setup\n")

    code = file_check_helper.main(
        [str(tmp_path), "--repo-file", "README.md", "--readme-sections", "Setup,Usage"]
    )

    assert code == 1
    assert json.loads(capsys.readouterr().out) == {
        "checks": [
            {
                "check": "repo_file:README.md",
                "result": "pass",
                "reason": None,
                "missing": [],
            },
            {
                "check": "readme_sections:Setup,Usage",
                "result": "fail",
                "reason": None,
                "missing": ["Usage"],
            },
        ],
        "readme_excerpt": {"text": "# Setup\n", "truncated": False},
    }


def test_the_command_exits_2_when_the_folder_is_missing(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        file_check_helper.main([str(tmp_path / "nothing")])

    assert stopped.value.code == 2


def test_dry_run_lists_the_checks_and_reads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_reading(*args: object) -> None:
        raise AssertionError("the repository was read")

    monkeypatch.setattr(file_check_helper, "_read_readme", no_reading)
    monkeypatch.setattr(file_check_helper, "_inside", no_reading)

    code = file_check_helper.main(
        [
            str(tmp_path),
            "--repo-file",
            "a.txt",
            "--readme-sections",
            "Setup",
            "--dry-run",
        ]
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == {
        "ok": True,
        "would_run": ["repo_file:a.txt", "readme_sections:Setup"],
    }


def test_check_says_whether_the_folder_can_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert file_check_helper.main([str(tmp_path), "--check"]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "reason": None}

    def refuse(self: Path) -> None:
        raise PermissionError

    monkeypatch.setattr(Path, "iterdir", refuse)

    assert file_check_helper.main([str(tmp_path), "--check"]) == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "folder_unreadable"


@pytest.mark.parametrize("chars", ["0", "-1"])
def test_an_excerpt_limit_that_is_not_positive_is_refused(
    tmp_path: Path, chars: str
) -> None:
    with pytest.raises(SystemExit) as stopped:
        file_check_helper.main([str(tmp_path), f"--excerpt-chars={chars}"])

    assert stopped.value.code == 2


def _config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "checks.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_config_file_supplies_the_options(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "README.md", "# Setup")
    config = _config(
        tmp_path,
        'repo-file: "README.md"\nreadme-sections: "Setup"\nexcerpt-chars: "3"\n',
    )

    assert file_check_helper.main([str(tmp_path), "--config", config]) == 0

    output = json.loads(capsys.readouterr().out)
    assert [check["result"] for check in output["checks"]] == ["pass", "pass"]
    assert output["readme_excerpt"] == {"text": "# S", "truncated": True}


def test_the_command_line_wins_over_the_config_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path, 'repo-file: "from-file.txt"\ndry-run: true\n')

    code = file_check_helper.main(
        [str(tmp_path), "--config", config, "--repo-file", "a.txt", "--check"]
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "reason": None}


@pytest.mark.parametrize(
    "text",
    [
        "unknown: x",
        "excerpt-chars: 3",
        'excerpt-chars: "many"',
        'excerpt-chars: "-1"',
        "dry-run: true\ncheck: true",
    ],
)
def test_a_wrong_config_file_is_an_error(tmp_path: Path, text: str) -> None:
    with pytest.raises(SystemExit) as stopped:
        file_check_helper.main([str(tmp_path), "--config", _config(tmp_path, text)])

    assert stopped.value.code == 2


@pytest.mark.parametrize(
    ("in_file", "flags", "mode"),
    [
        ("dry-run", ["--check"], "check"),
        ("check", ["--dry-run"], "dry-run"),
        ("dry-run", ["--no-dry-run"], "run"),
        ("check", ["--no-check"], "run"),
        ("dry-run", [], "dry-run"),
        ("check", [], "check"),
    ],
)
def test_the_command_line_decides_the_mode_over_the_config_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    in_file: str,
    flags: list[str],
    mode: str,
) -> None:
    config = _config(tmp_path, f"{in_file}: true\n")

    assert file_check_helper.main([str(tmp_path), "--config", config, *flags]) == 0

    output = json.loads(capsys.readouterr().out)
    keys = {"dry-run": {"ok", "would_run"}, "check": {"ok", "reason"}}
    assert set(output) == keys.get(mode, {"checks", "readme_excerpt"})


def test_a_folder_that_cannot_be_listed_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(self: Path) -> None:
        raise PermissionError

    monkeypatch.setattr(Path, "iterdir", refuse)

    result = check_readme_sections(tmp_path, "Setup")

    assert (result.result, result.reason) == ("error", "readme_unreadable")
    assert readme_excerpt(tmp_path) is None


@pytest.mark.parametrize(
    ("argv", "result", "code"),
    [
        (["--repo-file", "README.md"], "pass", 0),
        (["--repo-file", "missing.txt"], "fail", 1),
        (["--repo-file", "../outside"], "error", 1),
        (["--repo-file", "README.md", "--readme-sections", "Usage"], "fail", 1),
    ],
)
def test_the_exit_status_says_whether_every_check_passed(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    result: str,
    code: int,
) -> None:
    _write(tmp_path, "README.md", "# Setup")

    assert file_check_helper.main([str(tmp_path), *argv]) == code

    checks = json.loads(capsys.readouterr().out)["checks"]
    assert checks[-1]["result"] == result


def test_a_readme_that_cannot_be_examined_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path, "README.md", "# Setup")

    def refuse(self: Path) -> bool:
        raise PermissionError

    monkeypatch.setattr(Path, "is_file", refuse)

    result = check_readme_sections(tmp_path, "Setup")

    assert (result.result, result.reason) == ("error", "readme_unreadable")
    assert readme_excerpt(tmp_path) is None


def test_a_folder_that_cannot_be_examined_is_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(self: Path) -> bool:
        raise PermissionError

    monkeypatch.setattr(Path, "is_dir", refuse)

    with pytest.raises(SystemExit) as stopped:
        file_check_helper.main([str(tmp_path)])

    assert stopped.value.code == 2

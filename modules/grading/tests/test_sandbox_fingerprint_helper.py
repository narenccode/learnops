"""The sandbox fingerprint helper (FR-G-04; grading design 3.1 and 9.2.2). Fictional files only.

The helper only reads text from a folder and prints JSON. It is the program the sandbox container
will run on a cloned repository; nothing here runs it on a real one.
"""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from grading.sandbox import fingerprint_helper
from grading.sandbox.fingerprint_helper import (
    DEFAULT_K,
    DEFAULT_WINDOW,
    MAX_VALUE_BYTES,
    main,
)
from grading.similarity.code_fingerprint import code_method_version, fingerprint_tree
from grading.similarity.fingerprint import Fingerprint, Method
from grading.similarity.settings import load_similarity_settings

APP = """\
class Shelf:
    def __init__(self):
        self.items = {}
        self.secret_marker = "hunter2-not-a-real-secret"

    def add(self, name, count):
        if count < 1:
            raise ValueError("count")
        self.items[name] = self.items.get(name, 0) + count

    def take(self, name):
        if self.items.get(name, 0) == 0:
            return False
        self.items[name] -= 1
        return True
"""


def repo(root: Path, files: dict[str, str] | None = None) -> Path:
    for name, content in (files or {"app.py": APP}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
    return root


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


# --- what it prints -------------------------------------------------------------------------------


def test_it_prints_the_fingerprint_in_the_shape_the_submit_function_takes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = repo(tmp_path / "r")
    code, out = run(capsys, str(folder))
    assert code == 0 and out["ok"] is True
    method = Method(DEFAULT_K, DEFAULT_WINDOW)
    fingerprint = out["fingerprint"]
    assert set(fingerprint) == {"method_version", "status", "value"}
    assert fingerprint["method_version"] == code_method_version(method)
    assert fingerprint["status"] == "ok"
    expected = fingerprint_tree(folder, method)
    assert Fingerprint.from_json(fingerprint["value"]) == expected.fingerprint
    assert out["files_used"] == 1 and out["skipped"] == {}


def test_the_defaults_are_the_similarity_settings_defaults() -> None:
    settings = load_similarity_settings({})
    assert (DEFAULT_K, DEFAULT_WINDOW) == (settings.method.k, settings.method.window)


def test_k_and_window_change_the_method_version(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = repo(tmp_path / "r")
    _, out = run(capsys, str(folder), "--k", "5", "--window", "3")
    assert out["fingerprint"]["method_version"] == code_method_version(Method(5, 3))


def test_nothing_of_the_files_is_printed_only_hashes_paths_and_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = repo(tmp_path / "r")
    main([str(folder)])
    printed = capsys.readouterr().out
    assert "hunter2" not in printed and "ValueError" not in printed
    assert str(tmp_path) not in printed
    marks = json.loads(printed)["fingerprint"]["value"]["hashes"]
    assert marks and all(path == "app.py" for _, path, _ in marks)


def test_the_value_fits_the_size_the_database_accepts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The submit function (migration 0013) refuses a value over 262,144 bytes of jsonb text."""
    assert MAX_VALUE_BYTES == 262144
    _, out = run(capsys, str(repo(tmp_path / "r")))
    text = json.dumps(out["fingerprint"]["value"], ensure_ascii=False)
    assert len(text.encode("utf-8")) <= MAX_VALUE_BYTES


def test_the_size_limit_is_measured_as_jsonb_text_with_its_spaces(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Postgres prints jsonb with `, ` and `: `, so a value is bigger there than in compact JSON.
    One byte under that size is refused, and exactly that size is accepted."""
    folder = repo(tmp_path / "r")
    _, out = run(capsys, str(folder))
    size = len(json.dumps(out["fingerprint"]["value"], ensure_ascii=False).encode())
    compact = len(
        json.dumps(out["fingerprint"]["value"], separators=(",", ":")).encode()
    )
    assert compact < size
    monkeypatch.setattr(fingerprint_helper, "MAX_VALUE_BYTES", size)
    assert run(capsys, str(folder))[0] == 0
    monkeypatch.setattr(fingerprint_helper, "MAX_VALUE_BYTES", size - 1)
    code, refused = run(capsys, str(folder))
    assert code == 1 and refused["reason"] == "fingerprint_too_large"


def test_a_starter_file_is_left_out_by_its_hash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = repo(
        tmp_path / "r", {"app.py": APP, "starter.py": APP.replace("Shelf", "Box")}
    )
    digest = hashlib.sha256(APP.replace("Shelf", "Box").encode("utf-8")).hexdigest()
    _, out = run(capsys, str(folder), "--starter-hash", digest)
    assert out["files_used"] == 1 and out["skipped"] == {"starter": 1}


@pytest.mark.parametrize("bad", ["abc", "G" * 64, "A" * 64, "a" * 63, ""])
def test_a_starter_hash_must_be_64_lower_case_hex_digits(
    tmp_path: Path, bad: str
) -> None:
    with pytest.raises(SystemExit) as raised:
        main([str(repo(tmp_path / "r")), "--starter-hash", bad])
    assert raised.value.code == 2


# --- a folder it cannot use ----------------------------------------------------------------------


def test_a_folder_with_nothing_to_read_is_not_checked_never_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = repo(tmp_path / "r", {".git/config": "x\n", "yarn.lock": "x\n"})
    code, out = run(capsys, str(folder))
    assert code == 1 and out["ok"] is False and out["reason"] == "no_files"
    assert out["fingerprint"]["status"] == "not_checked"
    assert out["fingerprint"]["value"] == {}
    assert out["fingerprint"]["method_version"] == code_method_version(
        Method(DEFAULT_K, DEFAULT_WINDOW)
    )


def test_a_fingerprint_too_big_for_the_database_is_not_checked_not_cut(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fingerprint_helper, "MAX_VALUE_BYTES", 100)
    code, out = run(capsys, str(repo(tmp_path / "r")))
    assert code == 1 and out["reason"] == "fingerprint_too_large"
    assert out["fingerprint"]["status"] == "not_checked"
    assert out["fingerprint"]["value"] == {}
    assert out["files_used"] == 1  # what was read is still said


def test_a_folder_that_does_not_exist_is_a_usage_error(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        main([str(tmp_path / "nothing")])
    assert raised.value.code == 2


# --- --dry-run, --check, --config ----------------------------------------------------------------


def test_dry_run_says_what_it_would_do_and_reads_no_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a file was read")

    monkeypatch.setattr(fingerprint_helper, "fingerprint_tree", refuse)
    code, out = run(capsys, str(repo(tmp_path / "r")), "--dry-run", "--k", "6")
    assert code == 0 and out == {
        "ok": True,
        "would_run": ["code_fingerprint"],
        "method_version": code_method_version(Method(6, DEFAULT_WINDOW)),
    }


def test_check_says_whether_the_folder_can_be_read_and_reads_no_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a file was read")

    monkeypatch.setattr(fingerprint_helper, "fingerprint_tree", refuse)
    code, out = run(capsys, str(repo(tmp_path / "r")), "--check")
    assert code == 0 and out == {"ok": True, "reason": None}


def test_dry_run_and_check_together_are_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        main([str(repo(tmp_path / "r")), "--dry-run", "--check"])
    assert raised.value.code == 2


def test_it_changes_nothing_in_the_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = repo(tmp_path / "r", {"app.py": APP, "sub/more.py": APP})

    def snapshot() -> list[tuple[str, int, int]]:
        return sorted(
            (str(p.relative_to(folder)), p.stat().st_size, p.stat().st_mtime_ns)
            for p in folder.rglob("*")
        )

    before = snapshot()
    for extra in ([], ["--dry-run"], ["--check"]):
        main([str(folder), *extra])
        capsys.readouterr()
    assert snapshot() == before


def _config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "helper.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_config_file_supplies_the_options(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = hashlib.sha256(APP.encode("utf-8")).hexdigest()
    config = _config(
        tmp_path, f'k: "5"\nwindow: "3"\nstarter-hash: "{digest}"\ndry-run: true\n'
    )
    code, out = run(capsys, str(repo(tmp_path / "r")), "--config", config)
    assert code == 0 and "would_run" in out
    assert out["method_version"] == code_method_version(Method(5, 3))


def test_the_command_line_wins_over_the_config_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path, 'k: "5"\ndry-run: true\n')
    _, out = run(
        capsys, str(repo(tmp_path / "r")), "--config", config, "--k", "9", "--dry-run"
    )
    assert out["method_version"] == code_method_version(Method(9, DEFAULT_WINDOW))


@pytest.mark.parametrize(
    "text",
    ['unknown: "1"\n', "k: 7\n", 'k: "seven"\n', 'k: "7"\nk: "8"\n', "- a\n"],
)
def test_a_wrong_config_file_is_a_usage_error(tmp_path: Path, text: str) -> None:
    with pytest.raises(SystemExit) as raised:
        main([str(repo(tmp_path / "r")), "--config", _config(tmp_path, text)])
    assert raised.value.code == 2


def test_a_k_or_window_outside_the_method_range_is_a_usage_error(
    tmp_path: Path,
) -> None:
    for argv in (["--k", "2"], ["--k", "51"], ["--window", "0"], ["--window", "101"]):
        with pytest.raises(SystemExit) as raised:
            main([str(repo(tmp_path / "r")), *argv])
        assert raised.value.code == 2


# --- it runs as the container will run it --------------------------------------------------------


def test_it_runs_as_a_module_and_prints_json(tmp_path: Path) -> None:
    folder = repo(tmp_path / "r")
    grading_root = Path(fingerprint_helper.__file__).parents[2]
    done = subprocess.run(
        [sys.executable, "-m", "grading.sandbox.fingerprint_helper", str(folder)],
        capture_output=True,
        text=True,
        cwd=grading_root,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["fingerprint"]["status"] == "ok"


def test_it_imports_only_the_standard_library_the_fingerprint_files_and_the_lazy_config() -> (
    None
):
    tree = ast.parse(Path(fingerprint_helper.__file__).read_text(encoding="utf-8"))
    allowed = {
        "grading.similarity.code_fingerprint",
        "grading.similarity.fingerprint",
        "grading.config",
        "grading.errors",
    }
    top_level = {
        node.module or "" for node in tree.body if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    for module in top_level:
        assert module.split(".")[0] in sys.stdlib_module_names or module in allowed
    lazy = {
        node.module
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for node in ast.walk(function)
        if isinstance(node, ast.ImportFrom)
    }
    assert lazy <= allowed

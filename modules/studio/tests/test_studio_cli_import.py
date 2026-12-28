"""FR-S-11, FR-S-08, OPS-05: `studio import-mbz <file>` writes the package a Moodle backup holds.

The backup is the B8.2 sample built by Studio. Test data only.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_reverse_import import add_activity, base_files, write

from studio.cli import main


@pytest.fixture
def backup(tmp_path: Path) -> Path:
    return write(base_files(), tmp_path)


def test_it_writes_the_package_into_a_new_folder(
    backup: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "out"
    assert main(["import-mbz", str(backup), "--output", str(target)]) == 0
    document = yaml.safe_load((target / "course.yaml").read_text("utf-8"))
    assert document["sections"] and list(target.rglob("*.md"))
    assert str(target) in capsys.readouterr().out
    assert main(["validate", str(target)]) == 0


@pytest.mark.parametrize("flag", ["--dry-run", "--check"])
def test_a_dry_run_and_a_check_write_nothing(
    backup: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    flag: str,
) -> None:
    before = sorted(tmp_path.rglob("*"))
    assert main(["import-mbz", str(backup), flag]) == 0
    assert sorted(tmp_path.rglob("*")) == before
    shown = capsys.readouterr().out
    if flag == "--dry-run":
        assert "course.yaml" in shown


def test_every_item_left_out_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = base_files()
    add_activity(
        files,
        "forum",
        190,
        section_id=11,
        title="Talk\x9b here",
        idnumber="talk",
    )
    path = write(files, tmp_path)
    assert main(["import-mbz", str(path), "--check"]) == 0
    shown = capsys.readouterr().out
    assert "Talk" in shown and "\x9b" not in shown


def test_problems_exit_1_and_the_package_is_still_written(tmp_path: Path) -> None:
    files = base_files()
    add_activity(
        files, "assign", 191, section_id=11, title="Second task", idnumber="second"
    )
    path = write(files, tmp_path)
    target = tmp_path / "out"
    assert main(["import-mbz", str(path), "--check"]) == 1
    assert main(["import-mbz", str(path), "--output", str(target)]) == 1
    assert (target / "course.yaml").is_file()


@pytest.mark.parametrize(
    "arguments",
    [
        [],  # no --output and no --dry-run or --check
        ["--dry-run", "--check"],
    ],
)
def test_a_command_that_cannot_run_exits_2(backup: Path, arguments: list[str]) -> None:
    assert main(["import-mbz", str(backup), *arguments]) == 2


def test_an_existing_folder_is_never_written_into(
    backup: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "out"
    target.mkdir()
    (target / "keep.txt").write_text("mine", encoding="utf-8")
    assert main(["import-mbz", str(backup), "--output", str(target)]) == 2
    assert [p.name for p in target.iterdir()] == ["keep.txt"]
    assert capsys.readouterr().err


@pytest.mark.parametrize("content", [None, b"not a backup"])
def test_a_missing_or_broken_file_exits_2_and_writes_nothing(
    tmp_path: Path, content: bytes | None, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "x.mbz"
    if content is not None:
        path.write_bytes(content)
    target = tmp_path / "out"
    assert main(["import-mbz", str(path), "--output", str(target)]) == 2
    assert not target.exists()
    assert capsys.readouterr().err


def test_options_can_come_from_the_config_file(backup: Path, tmp_path: Path) -> None:
    target = tmp_path / "out"
    config = tmp_path / "options.yaml"
    config.write_text(yaml.safe_dump({"output": str(target)}), encoding="utf-8")
    assert main(["import-mbz", str(backup), "--config", str(config)]) == 0
    assert (target / "course.yaml").is_file()

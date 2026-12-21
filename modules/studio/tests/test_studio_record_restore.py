"""FR-S-09, FR-S-06, OPS-05: `studio record-restore <report.json> --mbz <file>` records what the harness
found (design section 12 item 40). Test data only."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from studio.cli import main
from test_studio_build_grants_sql import README, ROLE, Account
from test_studio_migration import (
    URL,
    build,
    course,
    needs_database,
    one,
    package,
    version,
)

MBZ = b"the file the harness restored"
DIGEST = hashlib.sha256(MBZ).hexdigest()


def report(tmp_path: Path, **change: Any) -> Path:
    values = {
        "build_id": str(uuid4()),
        "moodle_version": "5.3",
        "outcome": "passed",
        "message": "Restored.",
        **change,
    }
    path = tmp_path / "restore.json"
    path.write_text(json.dumps(values), encoding="utf-8")
    return path


def mbz(tmp_path: Path, data: bytes = MBZ) -> Path:
    path = tmp_path / "file.mbz"
    path.write_bytes(data)
    return path


@pytest.mark.parametrize(
    "change",
    [
        {"outcome": "maybe"},
        {"build_id": "lab-b8-2-full"},
        {"moodle_version": ""},
        {"message": 5},
    ],
)
def test_a_report_that_is_not_the_harness_s_is_refused(
    tmp_path: Path, change: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    path = report(tmp_path, **change)
    assert main(["record-restore", str(path), "--mbz", str(mbz(tmp_path))]) == 2
    assert capsys.readouterr().err


def test_without_the_file_or_the_database_it_cannot_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("STUDIO_DATABASE_URL", raising=False)
    path = report(tmp_path)
    assert main(["record-restore", str(path)]) == 2  # no --mbz
    assert main(["record-restore", str(path), "--mbz", str(mbz(tmp_path))]) == 2
    missing = str(tmp_path / "none.json")
    assert main(["record-restore", missing, "--mbz", str(mbz(tmp_path))]) == 2


def test_undo_needs_only_the_build_id(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("STUDIO_DATABASE_URL", raising=False)
    assert main(["record-restore", "--undo", "--build-id", str(uuid4())]) == 2
    # It got as far as the database: no report and no file were asked for.
    assert "STUDIO_DATABASE_URL" in capsys.readouterr().err


@pytest.mark.parametrize(
    "arguments",
    [
        ["--undo"],
        ["--undo", "--build-id", "lab-b8-2-full"],
        ["--build-id", "0b6f3f0e-4b1a-4c43-9d6e-2f6c2f0a9b11"],
        [],
    ],
)
def test_a_build_id_is_for_undo_only_and_something_must_name_the_build(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["record-restore", *arguments]) == 2
    assert capsys.readouterr().err


class World:
    def __init__(self, db: Any, tmp_path: Path) -> None:
        self.db = db
        self.tmp_path = tmp_path
        self.build = build(
            db,
            version(db, package(db, course(db, 42))),
            state="generated",
            mbz_path="builds/x/y.mbz",
            mbz_sha256=DIGEST,
        )

    def run(self, *extra: str, data: bytes = MBZ, **change: Any) -> int:
        path = report(self.tmp_path, **{"build_id": str(self.build), **change})
        return main(
            [
                "record-restore",
                str(path),
                "--mbz",
                str(mbz(self.tmp_path, data)),
                *extra,
            ]
        )

    def state(self) -> Any:
        return self.db.execute(
            "SELECT restore_state, restore_result FROM studio.build WHERE id = %s",
            (self.build,),
        ).fetchone()

    def audit(self) -> int:
        return int(one(self.db, "SELECT count(*) FROM shared.audit_log"))


@pytest.fixture
def world(db: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setenv("STUDIO_DATABASE_URL", URL)
    return World(db, tmp_path)


@needs_database
@pytest.mark.parametrize("outcome", ["passed", "failed"])
def test_the_result_is_recorded_with_its_audit_entry(
    world: World, outcome: str
) -> None:
    assert world.run(outcome=outcome) == 0
    assert world.state() == (
        outcome,
        {"moodle_version": "5.3", "outcome": outcome, "message": "Restored."},
    )
    assert world.audit() == 1


@needs_database
def test_recording_the_same_result_again_changes_nothing(world: World) -> None:
    assert world.run() == 0
    assert world.run() == 0
    assert world.audit() == 1


@needs_database
def test_another_outcome_is_refused_until_the_first_is_undone(world: World) -> None:
    assert world.run(outcome="failed") == 0
    assert world.run(outcome="passed") == 1
    assert world.state()[0] == "failed"
    assert world.run("--undo") == 0
    assert world.state() == ("pending", None)
    assert world.run(outcome="passed") == 0


@needs_database
def test_a_recorded_result_is_undone_without_the_report(world: World) -> None:
    assert world.run() == 0
    assert main(["record-restore", "--undo", "--build-id", str(world.build)]) == 0
    assert world.state() == ("pending", None)
    assert world.audit() == 2


@needs_database
@pytest.mark.parametrize("flag", ["--dry-run", "--check"])
def test_a_dry_run_and_a_check_write_nothing(world: World, flag: str) -> None:
    assert world.run(flag) == 0
    assert world.state() == ("pending", None)
    assert world.audit() == 0


@needs_database
def test_a_different_file_an_unknown_build_or_an_unbuilt_one_is_refused(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert world.run(data=b"another file") == 1
    assert world.run(build_id=str(uuid4())) == 1
    world.db.execute("UPDATE studio.build SET state = 'queued'")
    assert world.run() == 1
    assert world.state() == ("pending", None)
    assert capsys.readouterr().out


@needs_database
def test_it_runs_with_only_the_documented_grants(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = README.read_text(encoding="utf-8")
    block = next(
        b for b in re.findall(r"```sql\n(.*?)```", text, re.S) if "studio_recorder" in b
    )
    grants = [
        g.strip().replace("studio_recorder", ROLE)
        for g in block.split(";")
        if g.strip()
    ]
    with Account(world.db, grants) as account:
        monkeypatch.setenv("STUDIO_DATABASE_URL", account.url)
        assert world.run() == 0
    assert world.state()[0] == "passed"

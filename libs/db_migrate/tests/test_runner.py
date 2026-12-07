"""The shared migration runner (PRD OPS-07, OPS-05) without a database.

A fake store stands in for PostgreSQL, so these tests show ordering, checks and the command line.
They do not show that any SQL runs; test_postgres.py does that where a database is given.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from db_migrate import cli
from db_migrate.discovery import discover
from db_migrate.runner import Applied, Migration, MigrationError, down, pending, up

REPO = Path(__file__).resolve().parents[3]
SHARED = "libs/db_migrate/migrations/shared"
URL = "postgresql://user:s3cretvalue@db.invalid/x"


class FakeStore:
    def __init__(self) -> None:
        self.rows: list[Applied] = []
        self.ran: list[str] = []
        self.fail_on = ""

    def applied(self) -> list[Applied]:
        return list(self.rows)

    def apply(self, migration: Migration) -> None:
        if migration.label == self.fail_on:
            raise RuntimeError(f"cannot reach {URL}")
        self.ran.append(f"up {migration.label}")
        self.rows.append(Applied(migration.area, migration.version, migration.checksum))

    def revert(self, migration: Migration) -> None:
        self.ran.append(f"down {migration.label}")
        gone = (migration.area, migration.version)
        self.rows = [r for r in self.rows if (r.area, r.version) != gone]


def write(
    root: Path,
    folder: str,
    stem: str,
    up_sql: str = "SELECT 1;",
    reversible: bool = True,
) -> None:
    target = root / folder
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{stem}.up.sql").write_text(up_sql, encoding="utf-8")
    if reversible:
        (target / f"{stem}.down.sql").write_text("SELECT 2;", encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    write(tmp_path, SHARED, "0002_second")
    write(tmp_path, SHARED, "0001_first")
    write(tmp_path, "modules/studio/migrations", "0001_package")
    write(tmp_path, "modules/checker/migrations", "0001_run")
    return tmp_path


def labels(migrations: list[Migration]) -> list[str]:
    return [m.label for m in migrations]


def test_shared_runs_first_then_modules_by_name_each_in_number_order(
    repo: Path,
) -> None:
    assert labels(discover(repo)) == [
        "shared/0001_first",
        "shared/0002_second",
        "checker/0001_run",
        "studio/0001_package",
    ]


def test_the_repository_migrations_are_found() -> None:
    assert labels(discover(REPO))[:2] == [
        "shared/0001_course_link",
        "shared/0002_audit_log",
    ]


@pytest.mark.parametrize(
    "stem,reversible,expected",
    [
        ("0003_no_down", False, "has no down file"),
        ("3_short_number", True, "is not named"),
        ("0002_same_number", True, "used twice"),
        ("0004_gap", True, "expected 0003"),
    ],
)
def test_a_wrong_migration_folder_is_refused(
    repo: Path, stem: str, reversible: bool, expected: str
) -> None:
    write(repo, SHARED, stem, reversible=reversible)
    with pytest.raises(MigrationError, match=expected):
        discover(repo)


def test_up_applies_only_what_is_pending(repo: Path) -> None:
    store = FakeStore()
    assert len(up(store, discover(repo))) == 4
    assert up(store, discover(repo)) == []


def test_down_reverts_the_newest_of_one_area_only(repo: Path) -> None:
    store = FakeStore()
    up(store, discover(repo))
    reverted = down(store, discover(repo), "studio")
    assert reverted is not None and reverted.label == "studio/0001_package"
    assert labels(pending(store, discover(repo))) == ["studio/0001_package"]
    assert down(store, discover(repo), "studio") is None


def test_shared_cannot_be_reverted_while_a_module_is_applied(repo: Path) -> None:
    store = FakeStore()
    up(store, discover(repo))
    with pytest.raises(MigrationError, match="checker, studio"):
        down(store, discover(repo), "shared")
    down(store, discover(repo), "checker")
    down(store, discover(repo), "studio")
    reverted = down(store, discover(repo), "shared")
    assert reverted is not None and reverted.label == "shared/0002_second"


def test_a_changed_applied_migration_is_refused(repo: Path) -> None:
    store = FakeStore()
    up(store, discover(repo))
    write(repo, SHARED, "0001_first", up_sql="SELECT 99;")
    with pytest.raises(MigrationError, match="was changed after it was applied"):
        up(store, discover(repo))


def test_an_applied_migration_that_is_gone_is_refused(repo: Path) -> None:
    store = FakeStore()
    up(store, discover(repo))
    for path in (repo / "modules/studio/migrations").iterdir():
        path.unlink()
    with pytest.raises(MigrationError, match="studio 0001"):
        pending(store, discover(repo))


# --- the command line ----------------------------------------------------------------------


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    fake = FakeStore()

    @contextmanager
    def opened(url: str, *, write: bool) -> Iterator[FakeStore]:
        yield fake

    monkeypatch.setattr(cli, "open_store", opened)
    monkeypatch.setenv("DATABASE_URL", URL)
    return fake


def run(repo: Path, *arguments: str) -> int:
    return cli.main([*arguments, "--root", str(repo)])


def test_dry_run_changes_nothing(
    repo: Path, store: FakeStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(repo, "up", "--dry-run") == 0
    assert store.ran == []
    assert "Would apply shared/0001_first" in capsys.readouterr().out


def test_check_is_1_while_pending_and_0_when_done(repo: Path, store: FakeStore) -> None:
    assert run(repo, "up", "--check") == 1
    assert store.ran == []
    assert run(repo, "up") == 0
    assert run(repo, "up", "--check") == 0
    assert run(repo, "status") == 0


def test_up_names_what_was_applied_and_what_failed(
    repo: Path, store: FakeStore, capsys: pytest.CaptureFixture[str]
) -> None:
    store.fail_on = "checker/0001_run"
    assert run(repo, "up") == 2
    shown = capsys.readouterr()
    assert "Applied shared/0001_first" in shown.out
    assert "Applied shared/0002_second" in shown.out
    assert "checker/0001_run failed with a RuntimeError" in shown.err
    assert "s3cretvalue" not in shown.out + shown.err


def test_down_check_speaks_about_the_revert(
    repo: Path, store: FakeStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(repo, "up") == 0
    capsys.readouterr()
    assert run(repo, "down", "studio", "--check") == 1
    assert "would revert studio/0001_package" in capsys.readouterr().out
    assert run(repo, "down", "shared", "--check") == 2  # modules are still applied
    assert run(repo, "down", "studio") == 0
    assert run(repo, "down", "studio", "--check") == 0
    assert store.ran[-1] == "down studio/0001_package"


def test_down_needs_an_area_and_dry_run_reverts_nothing(
    repo: Path, store: FakeStore
) -> None:
    assert run(repo, "up") == 0
    with pytest.raises(SystemExit):
        run(repo, "down")
    assert run(repo, "down", "studio", "--dry-run") == 0
    assert not any(line.startswith("down") for line in store.ran)
    assert run(repo, "down", "studio") == 0
    assert store.ran[-1] == "down studio/0001_package"


def test_a_missing_database_url_is_exit_2(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert run(repo, "status") == 2
    assert "DATABASE_URL is not set" in capsys.readouterr().err


def test_a_database_error_is_exit_2_without_the_address(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(url: str, *, write: bool) -> None:
        raise RuntimeError(f"cannot reach {url}")

    monkeypatch.setattr(cli, "open_store", broken)
    monkeypatch.setenv("DATABASE_URL", URL)
    assert run(repo, "up") == 2
    shown = capsys.readouterr().err
    assert "RuntimeError" in shown and "s3cretvalue" not in shown


def test_the_config_file_follows_decision_0020(
    repo: Path, store: FakeStore, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "c.yaml"
    config.write_text("dry-run: true\n", encoding="utf-8")
    assert run(repo, "up", "--config", str(config)) == 0
    assert store.ran == []
    assert run(repo, "up", "--config", str(config), "--check") == 2
    config.write_text("database-url: s3cretvalue\n", encoding="utf-8")
    assert run(repo, "up", "--config", str(config)) == 2
    config.write_text("dry-run: !!bool s3cretvalue\n", encoding="utf-8")
    assert run(repo, "up", "--config", str(config)) == 2
    shown = capsys.readouterr().err
    assert "unknown key" in shown and "s3cretvalue" not in shown


def test_a_repeated_config_key_is_refused_and_nothing_runs(
    repo: Path, store: FakeStore, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "c.yaml"
    config.write_text("dry-run: true\ndry-run: false\n", encoding="utf-8")
    assert run(repo, "up", "--config", str(config)) == 2
    assert store.ran == []
    assert "dry-run twice" in capsys.readouterr().err


def test_an_unknown_argument_is_refused_without_repeating_its_value(
    repo: Path, store: FakeStore, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as refused:
        run(repo, "up", f"--url={URL}", URL)
    assert refused.value.code == 2
    error = capsys.readouterr().err
    assert "--url" in error
    assert "s3cretvalue" not in error
    assert store.ran == []

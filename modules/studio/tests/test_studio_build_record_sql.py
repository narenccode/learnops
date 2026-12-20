"""FR-S-11, FR-S-09, OPS-05: `studio build` is tied to a stored package version and keeps a build record
(the guide's decision of 20 December 2026). Real PostgreSQL; the B8.2 sample is the only package."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from studio import cli
from studio.package_store import Author, create_package
from test_studio_build_grants_sql import README, ROLE, Account
from test_studio_cli import SAMPLE
from test_studio_migration import URL, needs_database, one

pytestmark = needs_database


@pytest.fixture
def setup(
    db: Any, course: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """A migrated database and a storage folder, named in the environment the command reads."""
    from psycopg.conninfo import make_conninfo

    from media_storage.config import create_store

    from studio.config import Settings

    root = tmp_path / "store"
    name = one(db, "SELECT current_database()")
    monkeypatch.setenv("STUDIO_DATABASE_URL", _url(name, make_conninfo, str(URL)))
    monkeypatch.setenv("STUDIO_STORAGE_ROOT", str(root))
    settings = Settings.from_env({"STUDIO_STORAGE_ROOT": str(root)})
    assert settings.storage is not None
    create_package(
        db,
        create_store(settings.storage),
        course(db, 1),
        "sample",
        SAMPLE,
        Author(iss="https://moodle.invalid", sub="test-mentor"),
    )
    return root


def _url(name: str, make_conninfo: Any, url: str) -> str:
    """The test server's address with this test's database, in the URL form the settings accept."""
    base = url.rsplit("/", 1)[0]
    return f"{base}/{name}"


def build_id_in(text: str) -> UUID:
    line = next(line for line in text.splitlines() if line.startswith("Build record: "))
    return UUID(line.removeprefix("Build record: ").split(" ")[0].rstrip("."))


def test_a_build_keeps_a_record_with_the_version_and_hashes(
    setup: Path, db: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "out.mbz"
    assert cli.main(["build", str(SAMPLE), "--output", str(target)]) == 0
    out = capsys.readouterr().out
    state, sha, key, number = db.execute(
        "SELECT b.state, b.mbz_sha256, b.mbz_path, v.version_no FROM studio.build b "
        "JOIN studio.package_version v ON v.id = b.package_version_id WHERE b.id = %s",
        (build_id_in(out),),
    ).fetchone()
    assert (state, number) == ("generated", 1)
    assert sha == hashlib.sha256(target.read_bytes()).hexdigest()
    assert (setup / key).read_bytes() == target.read_bytes()
    assert (
        one(db, "SELECT count(*) FROM shared.audit_log WHERE action = 'build.request'")
        == 1
    )


def test_a_package_that_is_not_stored_is_not_built(
    setup: Path, db: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    changed = tmp_path / "changed"
    import shutil

    shutil.copytree(SAMPLE, changed)
    (changed / "extra.md").write_text("a change", encoding="utf-8")
    target = tmp_path / "out.mbz"
    assert cli.main(["build", str(changed), "--output", str(target)]) == 1
    assert not target.exists()
    assert one(db, "SELECT count(*) FROM studio.build") == 0
    assert "Upload" in capsys.readouterr().out


@pytest.mark.parametrize("flag", ["--check", "--dry-run"])
def test_a_check_and_a_dry_run_say_the_version_and_write_nothing(
    setup: Path, db: Any, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    assert cli.main(["build", str(SAMPLE), flag]) == 0
    assert "sample, version 1" in capsys.readouterr().out
    assert one(db, "SELECT count(*) FROM studio.build") == 0


def test_undo_removes_the_record_and_its_file(
    setup: Path, db: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["build", str(SAMPLE), "--output", str(tmp_path / "a.mbz")]) == 0
    made = build_id_in(capsys.readouterr().out)
    key = one(db, "SELECT mbz_path FROM studio.build WHERE id = %s", made)
    assert cli.main(["build", "--undo", str(made), "--dry-run"]) == 0
    assert (setup / key).is_file()
    assert cli.main(["build", "--undo", str(made)]) == 0
    assert one(db, "SELECT count(*) FROM studio.build") == 0
    assert not (setup / key).exists()


def test_undo_never_removes_a_mentor_s_build_or_an_unknown_one(
    setup: Path, db: Any
) -> None:
    db.execute(
        "INSERT INTO studio.build (package_version_id, mode, requested_by_iss, requested_by_sub) "
        "SELECT id, 'full', 'https://moodle.invalid', 'test-mentor' FROM studio.package_version"
    )
    mentors = one(db, "SELECT id FROM studio.build")
    assert cli.main(["build", "--undo", str(mentors)]) == 1
    assert cli.main(["build", "--undo", str(uuid4())]) == 1
    assert one(db, "SELECT count(*) FROM studio.build") == 1


def test_it_builds_and_undoes_with_only_the_documented_grants(
    setup: Path,
    db: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    blocks = re.findall(r"```sql\n(.*?)```", README.read_text(encoding="utf-8"), re.S)
    block = next(b for b in blocks if "studio_builder" in b)
    grants = [
        line.strip().replace("studio_builder", ROLE)
        for line in block.split(";")
        if line.strip()
    ]
    with Account(db, grants) as account:
        monkeypatch.setenv("STUDIO_DATABASE_URL", account.url)
        assert (
            cli.main(["build", str(SAMPLE), "--output", str(tmp_path / "a.mbz")]) == 0
        )
        made = build_id_in(capsys.readouterr().out)
        assert cli.main(["build", "--undo", str(made)]) == 0


def test_the_command_s_account_cannot_touch_a_mentor_s_build(
    setup: Path, db: Any
) -> None:
    """SEC-09 (review of #543): the database refuses it, not only the command."""
    import psycopg

    db.execute(
        "INSERT INTO studio.build (package_version_id, mode, state, mbz_path, mbz_sha256, "
        "requested_by_iss, requested_by_sub) SELECT id, 'full', 'generated', 'b.mbz', "
        "repeat('a', 64), 'https://moodle.invalid', 'test-mentor' FROM studio.package_version"
    )
    mentors = one(db, "SELECT id FROM studio.build")
    blocks = re.findall(r"```sql\n(.*?)```", README.read_text(encoding="utf-8"), re.S)
    block = next(b for b in blocks if "studio_builder" in b)
    grants = [
        g.strip().replace("studio_builder", ROLE) for g in block.split(";") if g.strip()
    ]
    with Account(db, grants) as account:
        with psycopg.connect(account.url, autocommit=True) as connection:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute("DELETE FROM studio.build WHERE id = %s", (mentors,))
            gone = connection.execute(
                "SELECT * FROM studio.delete_cli_build(%s)", (mentors,)
            ).fetchall()
            assert gone == []
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute("UPDATE studio.build SET mbz_path = 'x.mbz'")
            changed = connection.execute(
                "UPDATE studio.cli_build SET mbz_path = 'x.mbz', state = 'failed'"
            ).rowcount
            assert changed == 0
            with pytest.raises(psycopg.errors.WithCheckOptionViolation):
                connection.execute(
                    "INSERT INTO studio.cli_build (package_version_id, mode, requested_by_iss, "
                    "requested_by_sub) SELECT package_version_id, 'full', 'https://moodle.invalid', "
                    "'test-mentor' FROM studio.build"
                )
    assert one(db, "SELECT count(*) FROM studio.build") == 1
    assert one(db, "SELECT mbz_path FROM studio.build") == "b.mbz"
    assert one(db, "SELECT state FROM studio.build") == "generated"

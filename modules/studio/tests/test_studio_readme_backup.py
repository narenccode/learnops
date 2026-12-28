"""OPS-08: the backup the README tells an operator to take can be restored."""

from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
DUMPS = [line for line in README.splitlines() if line.startswith("pg_dump")]


def test_a_dump_in_the_readme_is_the_whole_database_or_holds_shared_and_studio() -> (
    None
):
    # `studio.package.course_link_id` points at `shared.course_link`, so a dump of `studio` alone
    # cannot be restored.
    assert len(DUMPS) >= 3
    for line in DUMPS:
        assert "--schema" not in line or (
            "--schema=shared" in line and "--schema=studio" in line
        ), line


def test_the_readme_dumps_the_whole_database_for_a_deployment_that_shares_one() -> None:
    # `shared.schema_migration` lists every module's migrations. Restoring `shared` without the
    # other modules' schemas leaves Video and Checker without tables, and `db_migrate up --check`
    # still says "Nothing to apply".
    lines = README.splitlines()
    heading = next(
        n for n, x in enumerate(lines) if x.startswith("# One database serves")
    )
    assert (
        lines[heading + 1].startswith("pg_dump")
        and "--schema" not in lines[heading + 1]
    )
    assert "--schema" not in DUMPS[-1]  # the dump before the Undo
    assert "shared.schema_migration" in README


def test_the_readme_gives_the_studio_only_restore_with_its_fix() -> None:
    delete = "DELETE FROM shared.schema_migration WHERE area NOT IN ('shared','studio')"
    assert delete in README
    assert README.index(delete) < README.index("db_migrate up", README.index(delete))


def test_the_readme_says_the_dump_is_kept_like_the_database() -> None:
    # A dump of `shared` carries the audit log and the LTI issuer and subject of every course.
    assert "kept like the database" in README

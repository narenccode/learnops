"""OPS-08: the backup the README tells an operator to take can be restored."""

from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def test_every_database_dump_in_the_readme_includes_the_shared_schema() -> None:
    # `studio.package.course_link_id` points at `shared.course_link`. A dump of `studio` alone
    # cannot be restored: the foreign key fails, or the course gets a new link and loses its packages.
    dumps = [line for line in README.splitlines() if line.startswith("pg_dump")]
    assert len(dumps) >= 2
    for line in dumps:
        assert "--schema=shared" in line and "--schema=studio" in line, line


def test_the_readme_restores_into_an_empty_database() -> None:
    # With `shared` in the dump there are no tables to create first.
    [restore] = [line for line in README.splitlines() if line.startswith("# restore:")]
    assert "empty database" in restore and "after the shared tables" not in restore

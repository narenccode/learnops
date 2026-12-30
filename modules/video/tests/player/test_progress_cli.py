"""FR-X-13: `python -m video.progress remove`. A fake repository, made-up ids."""

import pytest

from video.progress.cli import Found, main

ENV = {"VIDEO_DATABASE_URL": "made-up"}


class Repo:
    def __init__(self, rows: int = 3) -> None:
        self.rows = rows
        self.removed: list[tuple[str | None, str | None, str | None]] = []

    def find(self, folder: str | None, sub: str | None, iss: str | None) -> Found:
        return Found(watched=self.rows, answers=0)

    def remove(self, folder: str | None, sub: str | None, iss: str | None) -> Found:
        self.removed.append((folder, sub, iss))
        return Found(watched=self.rows, answers=0)

    def close(self) -> None:
        pass


def run(repo: Repo, *args: str, reply: str = "yes") -> int:
    return main(["remove", *args], env=ENV, connect=lambda _: repo, ask=lambda _: reply)


PERSON = ("--sub", "7", "--iss", "https://moodle.invalid")


@pytest.mark.parametrize("flag", ["--check", "--dry-run"])
def test_check_and_dry_run_change_nothing(flag: str) -> None:
    repo = Repo()
    assert run(repo, *PERSON, flag) == 0 and repo.removed == []


def test_deleting_needs_a_typed_yes() -> None:
    repo = Repo()
    assert run(repo, *PERSON, reply="y") == 2 and repo.removed == []
    assert run(repo, *PERSON) == 0
    assert repo.removed == [(None, "7", "https://moodle.invalid")]
    assert run(repo, "--lesson", "courses/intro/01-a/01-b") == 0
    assert repo.removed[-1] == ("courses/intro/01-a/01-b", None, None)


@pytest.mark.parametrize(
    "args", [(), ("--sub", "7", "--lesson", "courses/a/b/c"), ("--lesson", "../x")]
)
def test_exactly_one_target_is_needed(args: tuple[str, ...]) -> None:
    repo = Repo()
    assert run(repo, *args) == 2 and repo.removed == []


def test_nothing_to_delete_asks_nothing() -> None:
    repo = Repo(rows=0)
    assert run(repo, *PERSON, reply="no") == 0 and repo.removed == []


@pytest.mark.parametrize(
    "args",
    [
        ("--sub", "7"),  # a sub means a person only together with its issuer
        ("--sub", "7", "--iss", ""),
        ("--iss", "https://moodle.invalid"),
        ("--lesson", "courses/a/b/c", "--iss", "https://moodle.invalid"),
    ],
)
def test_a_person_is_named_by_issuer_and_sub(args: tuple[str, ...]) -> None:
    repo = Repo()
    assert run(repo, *args) == 2 and repo.removed == []

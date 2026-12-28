import pytest

from video.reprocess.cli import main
from video.reprocess.repository import Refused

ENV = {"VIDEO_DATABASE_URL": "postgresql://unused"}
FOLDER = "courses/intro/01-a/01-b"


class Repo:
    def __init__(self, refuse: str = "") -> None:
        self.refuse, self.asked = refuse, []  # type: ignore[var-annotated]

    def request(
        self, course: str, lesson_id: str, version: str, *, dry_run: bool
    ) -> None:
        if self.refuse:
            raise Refused(self.refuse)
        self.asked.append((course, lesson_id, dry_run))


@pytest.mark.parametrize(
    ("flags", "dry_run"), [([], False), (["--dry-run"], True), (["--check"], True)]
)
def test_the_lesson_folder_is_asked_for(flags: list[str], dry_run: bool) -> None:
    repo = Repo()
    assert main([FOLDER, *flags], env=ENV, connect=lambda url: repo) == 0
    assert repo.asked == [("intro", "01-a/01-b", dry_run)]


@pytest.mark.parametrize(
    "folder", ["intro/01-a", "courses/intro/../x", "courses/In tro/a/b"]
)
def test_only_a_lesson_folder_is_accepted(folder: str) -> None:
    repo = Repo()
    assert main([folder], env=ENV, connect=lambda url: repo) == 2
    assert repo.asked == []


def test_a_refusal_is_1_and_a_missing_database_is_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main([FOLDER], env=ENV, connect=lambda url: Repo("Busy.")) == 1
    assert main([FOLDER], env={}) == 2
    assert "VIDEO_DATABASE_URL" in capsys.readouterr().err

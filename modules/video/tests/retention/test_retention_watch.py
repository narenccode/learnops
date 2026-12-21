"""FR-V-15 (part): `--watch` runs `--apply` every RETENTION_INTERVAL_HOURS until stopped.

The stop signal is a fake whose `wait()` records the waits and says "stop" after a number of passes, so
no test sleeps. It never removes lessons: that needs a typed yes and stays a by-hand command.
"""

from pathlib import Path
from typing import Any

import pytest

from media_storage.local import LocalStore
from video.retention import cli
from video.retention.repository import RawFiles

from tests.retention.test_retention import ENV, FOLDER, LESSON, RAW, FakeRepository


class FakeStop:
    """`wait(seconds)` is False for the first `passes` calls, then True (stop)."""

    def __init__(self, passes: int) -> None:
        self.passes = passes
        self.waits: list[float] = []

    def wait(self, seconds: float) -> bool:
        self.waits.append(seconds)
        return len(self.waits) > self.passes


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    made = LocalStore(tmp_path / "media")
    made.put_bytes(RAW, b"raw")
    made.put_bytes(f"{FOLDER}/lesson.json", b"{}")
    return made


def watch(
    store: LocalStore,
    connect: Any,
    stop: FakeStop,
    *args: str,
    env: dict[str, str] | None = None,
) -> int:
    return cli.main(
        ["--watch", *args], env={**ENV, **(env or {})}, store=store,
        connect=connect, ask=lambda prompt: "yes", stop=stop,
    )  # fmt: skip


def test_it_applies_at_once_and_then_every_interval(store: LocalStore) -> None:
    class OnceDue(FakeRepository):
        def due_raw(self, days: int) -> list[RawFiles]:
            due, self.raw = (
                self.raw,
                [],
            )  # like the database: once deleted, no longer due
            return due

    repo, stop, opened = OnceDue(), FakeStop(passes=3), []
    repo.raw = [RawFiles(LESSON, (RAW,))]

    def connect(url: str) -> FakeRepository:
        opened.append(
            url
        )  # a new connection each pass, so a dropped one cannot end the watcher
        return repo

    assert watch(store, connect, stop, "--apply") == 0
    assert stop.waits == [
        0,
        86400,
        86400,
        86400,
    ]  # the first pass is at once, then daily
    assert len(opened) == 3 and not store.exists(RAW)
    assert repo.changes == [
        ("raw", "lesson-1")
    ]  # deleted once, the later passes found nothing


def test_the_interval_is_set_in_hours(store: LocalStore) -> None:
    stop = FakeStop(passes=1)
    watch(
        store,
        lambda url: FakeRepository(),
        stop,
        "--apply",
        env={"RETENTION_INTERVAL_HOURS": "6"},
    )
    assert stop.waits == [0, 6 * 3600]


@pytest.mark.parametrize("bad", ["0", "abc", "-1", "169", "1.5"])
def test_a_bad_interval_is_refused_before_anything_is_opened(
    store: LocalStore, bad: str, capsys: pytest.CaptureFixture[str]
) -> None:
    stop = FakeStop(passes=1)

    def connect(url: str) -> FakeRepository:
        raise AssertionError("must not connect")

    assert (
        watch(store, connect, stop, "--apply", env={"RETENTION_INTERVAL_HOURS": bad})
        == 2
    )
    assert "RETENTION_INTERVAL_HOURS" in capsys.readouterr().err and stop.waits == []


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--apply", "--lessons"],
        ["--apply", "--dry-run"],
        ["--check"],
        ["--restore", FOLDER],
    ],
    ids=["no-apply", "lessons", "dry-run", "check", "restore"],
)
def test_it_only_ever_watches_a_plain_apply(
    store: LocalStore, args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """Lessons need a typed yes, and a check, a dry run or a restore is a single look."""
    stop = FakeStop(passes=1)

    def connect(url: str) -> FakeRepository:
        raise AssertionError("must not connect")

    code = watch(store, connect, stop, *args, env={"VIDEO_LESSON_MAX_AGE_DAYS": "365"})
    assert code == 2 and stop.waits == []
    assert "--watch" in capsys.readouterr().err


def test_a_first_pass_that_cannot_run_ends_the_watch_with_2(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    stop = FakeStop(passes=3)
    code = watch(
        store,
        lambda url: FakeRepository(),
        stop,
        "--apply",
        env={"RETENTION_RAW_DAYS": "soon"},
    )
    assert code == 2 and stop.waits == [
        0
    ]  # a wrong setting is told once, not every day
    assert "RETENTION_RAW_DAYS" in capsys.readouterr().err


def test_a_later_pass_that_fails_is_reported_and_the_watch_goes_on(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, stop, calls = FakeRepository(), FakeStop(passes=3), []
    repo.raw = [RawFiles(LESSON, (RAW,))]

    def connect(url: str) -> FakeRepository:
        calls.append(url)
        if len(calls) == 2:
            raise ConnectionError("password=s3cretvalue host=db.invalid")
        return repo

    assert watch(store, connect, stop, "--apply") == 0
    shown = capsys.readouterr()
    assert len(calls) == 3 and stop.waits == [0, 86400, 86400, 86400]
    assert "ConnectionError" in shown.err and "s3cretvalue" not in shown.err + shown.out
    assert not store.exists(RAW)

import threading
from datetime import UTC, datetime
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from media_storage.base import MediaStore
from media_storage.config import StorageSettings, create_store
from video.bbb.cli import main
from video.bbb.client import BbbError, Recording
from video.bbb.repository import Course, Lesson

SERVER = "https://bbb.lab.invalid/"
ON = {"FEATURE_BBB_INTAKE": "true"}
FILE = "video-0.m4v"  # the file the lab BigBlueButton names on its player page


class Source:
    def __init__(
        self, *recordings: Recording, broken: bool = False, no_file: bool = False
    ) -> None:
        self.found, self.broken, self.no_file = list(recordings), broken, no_file
        self.downloaded: list[str] = []

    def recordings(self) -> list[Recording]:
        return self.found

    def on_server(self, url: str) -> bool:
        return url.startswith(SERVER)

    def video_file(self, url: str) -> str:
        if self.no_file:
            raise BbbError("no video file on the playback page")
        return url + FILE if url.endswith("/") else url

    def download(self, url: str, destination: Path) -> None:
        self.downloaded.append(url)
        if self.broken:
            raise BbbError("download failed")
        destination.write_bytes(b"video")


class Repo:
    def __init__(self, links: int = 1) -> None:
        self.links = [("https://moodle.invalid", "7", "AI 101")] * links
        self.lessons: dict[str, Lesson] = {}
        self.queued: list[tuple[str, int]] = []
        self.polls = 0
        self.failures: dict[str, int] = {}
        self.old: list[str] = []  # records left uploading for over a day

    def poll_succeeded(self) -> None:
        self.polls += 1

    def last_poll(self) -> datetime | None:
        return datetime(2026, 12, 14, tzinfo=UTC) if self.polls else None

    def courses(self, moodle_course_id: int) -> list[tuple[str, str, str]]:
        return self.links if moodle_course_id == 7 else []

    @contextmanager
    def claim(self, record_id: str) -> Iterator[bool]:
        yield True

    def lesson(self, record_id: str) -> Lesson | None:
        return self.lessons.get(record_id)

    def next_lesson_id(self, course_slug: str, cohort: str, topic: str) -> str:
        return f"live-{cohort}/{len(self.lessons) + 1:02d}-{topic}"

    def create(
        self, record_id: str, course: Course, lesson_id: str, title: str
    ) -> Lesson:
        lesson = Lesson(f"id-{record_id}", course, lesson_id, "uploading")
        self.lessons[record_id] = lesson
        return lesson

    def failed(self, lesson: Lesson) -> bool:
        self.failures[lesson.id] = self.failures.get(lesson.id, 0) + 1
        return self.failures[lesson.id] >= 3

    def gave_up(self, lesson: Lesson) -> bool:
        return self.failures.get(lesson.id, 0) >= 3

    def given_up(self) -> list[tuple[str, str]]:
        return [
            (record, lesson.folder)
            for record, lesson in self.lessons.items()
            if self.gave_up(lesson)
        ]

    def stuck(self) -> list[tuple[str, str]]:
        return [
            (r, self.lessons[r].folder)
            for r in self.old
            if not self.gave_up(self.lessons[r])
        ]

    def queue(self, lesson: Lesson, record_id: str, key: str, size: int) -> None:
        self.queued.append((key, size))
        self.lessons[record_id] = Lesson(
            lesson.id, lesson.course, lesson.lesson_id, "queued"
        )


def recording(
    record: str = "abc-1", course: str = "7", url: str | None = SERVER + "v.mp4"
) -> Recording:
    return Recording(record, "Intro to AI!", url, {"bbb-context-id": course})


@pytest.fixture
def store(tmp_path: Path) -> MediaStore:
    env = {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path / "media")}
    return create_store(StorageSettings.from_env(env))


def run(source: Source, repo: Repo, store: MediaStore, *argv: str) -> int:
    return main(list(argv), env=ON, source=source, repo=repo, store=store)


def test_a_recording_is_fetched_and_queued_once_in_the_live_class_folder(
    store: MediaStore,
) -> None:
    repo, source = Repo(), Source(recording())
    assert run(source, repo, store) == 0
    assert run(source, repo, store) == 0
    assert repo.lessons["abc-1"].folder == "courses/ai-101/live-all/01-intro-to-ai"
    assert repo.queued == [("raw/id-abc-1/main.mp4", 5)]
    assert store.read_bytes("raw/id-abc-1/main.mp4") == b"video"


@pytest.mark.parametrize("flags", [("--dry-run",), ("--check",)])
def test_dry_run_and_check_change_nothing(
    store: MediaStore, flags: tuple[str, ...]
) -> None:
    repo = Repo()
    assert run(Source(recording()), repo, store, *flags) == (
        1 if "--check" in flags else 0
    )
    assert repo.lessons == {} and repo.queued == [] and store.list_keys() == []


@pytest.mark.parametrize(
    ("found", "links"),
    [
        (recording(course="8"), 1),
        (recording(course="x"), 1),
        (recording(), 2),
        (recording(url=None), 1),
        (recording(url="https://other.invalid/v.mp4"), 1),
        (recording(record="../up"), 1),
    ],
)
def test_a_recording_that_cannot_be_placed_is_left(
    store: MediaStore, found: Recording, links: int
) -> None:
    repo = Repo(links)
    assert run(Source(found), repo, store) == 1
    assert repo.lessons == {} and store.list_keys() == []


def test_a_failed_download_is_tried_again_in_the_same_lesson(store: MediaStore) -> None:
    repo = Repo()
    assert run(Source(recording(), broken=True), repo, store) == 1
    assert repo.queued == []
    assert run(Source(recording()), repo, store) == 0
    assert len(repo.lessons) == 1 and len(repo.queued) == 1


def test_the_file_on_the_playback_page_is_downloaded_not_the_page(
    store: MediaStore,
) -> None:
    page = SERVER + "playback/video/abc-1/"
    repo, source = Repo(), Source(recording(url=page))
    assert run(source, repo, store) == 0
    assert source.downloaded == [page + FILE]


def test_a_page_with_no_video_file_is_a_failed_try_and_nothing_is_saved(
    store: MediaStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = Repo()
    source = Source(recording(url=SERVER + "playback/video/abc-1/"), no_file=True)
    assert run(source, repo, store) == 1
    assert source.downloaded == [] and repo.queued == [] and store.list_keys() == []
    assert repo.failures == {"id-abc-1": 1}


def test_the_intake_is_off_unless_switched_on(
    store: MediaStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([], env={}, source=Source(recording()), repo=Repo(), store=store) == 0
    assert "FEATURE_BBB_INTAKE" in capsys.readouterr().out


def test_an_unreachable_server_is_reported_without_details(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class Down(Source):
        def recordings(self) -> list[Recording]:
            raise BbbError("request failed")

    assert main([], env=ON, source=Down(), repo=Repo(), store=object()) == 2  # type: ignore[arg-type]
    assert "BBB_URL" in capsys.readouterr().err


def test_the_last_successful_poll_is_recorded_and_shown(
    store: MediaStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = Repo()
    run(Source(), repo, store, "--check")
    assert repo.polls == 0 and "No successful poll yet" in capsys.readouterr().out
    run(Source(), repo, store)
    run(Source(), repo, store, "--check")
    assert repo.polls == 1 and "2026-12-14" in capsys.readouterr().out


class Stop(threading.Event):
    """Records each wait and stops after `rounds` polls."""

    def __init__(self, rounds: int) -> None:
        super().__init__()
        self.rounds, self.waits = rounds, []  # type: ignore[var-annotated]

    def wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        return len(self.waits) > self.rounds


def test_watching_backs_off_while_unreachable_and_recovers(store: MediaStore) -> None:
    class Flaky(Source):
        calls = 0

        def recordings(self) -> list[Recording]:
            self.calls += 1
            if self.calls <= 5:
                raise BbbError("down")
            return []

    repo, stop = Repo(), Stop(7)
    code = main(["--watch"], env=ON, source=Flaky(), repo=repo, store=store, stop=stop)
    assert code == 0 and repo.polls == 2
    assert stop.waits == [0, 600, 1200, 2400, 3600, 3600, 300, 300]


@pytest.mark.parametrize(
    ("argv", "seconds"),
    [(["--watch", "--dry-run"], "300"), (["--watch"], "5"), (["--watch"], "x")],
)
def test_watching_refuses_a_dry_run_or_a_bad_interval(
    store: MediaStore, argv: list[str], seconds: str
) -> None:
    env = {**ON, "VIDEO_BBB_POLL_SECONDS": seconds}
    stop = Stop(1)
    assert (
        main(argv, env=env, source=Source(), repo=Repo(), store=store, stop=stop) == 2
    )
    assert stop.waits == []


class Counting(Source):
    def __init__(self, *recordings: Recording) -> None:
        super().__init__(*recordings, broken=True)
        self.downloads = 0

    def download(self, url: str, destination: Path) -> None:
        self.downloads += 1
        super().download(url, destination)


def test_a_download_that_always_fails_is_given_up_after_three_tries(
    store: MediaStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, source = Repo(), Counting(recording())
    for _ in range(3):
        assert run(source, repo, store) == 1
    assert source.downloads == 3
    assert "given up on" in capsys.readouterr().out
    for _ in range(2):
        assert run(source, repo, store) == 1
    assert source.downloads == 3  # no fourth download, however many polls follow
    assert store.list_keys() == []


def test_check_lists_what_was_given_up_and_what_is_stuck(
    store: MediaStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, source = Repo(), Counting(recording())
    for _ in range(3):
        run(source, repo, store)
    capsys.readouterr()
    assert run(Source(), repo, store, "--check") == 1
    out = capsys.readouterr().out
    assert "Given up on: abc-1 (courses/ai-101/live-all/01-intro-to-ai)" in out
    repo.failures.clear()  # reset: it is stuck instead
    repo.old = ["abc-1"]
    assert run(Source(), repo, store, "--check") == 1
    assert "Still uploading after 24 hours: abc-1" in capsys.readouterr().out
    repo.old = []
    assert run(Source(), repo, store, "--check") == 0

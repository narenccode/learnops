"""FR-V-07: the slide index, with a fake ffmpeg. The tests start no program."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from contracts import validate_slides

from video.slides import cli, step
from media_storage.base import StorageError
from media_storage.local import LocalStore
from video.transcode.runner import RunResult

LESSON = "courses/intro/01-basics/01-welcome"
DB = {"VIDEO_DATABASE_URL": "postgresql://unused"}
INDEX = f"{LESSON}/slides.json"
STAMP = "20261208T100000Z"


class SlideRunner:
    """Writes one thumbnail per time and reports the times as ffmpeg's showinfo filter does."""

    def __init__(
        self,
        times: Sequence[float] = (0, 5, 10.5),
        returncode: int = 0,
        files: int | None = None,
    ) -> None:
        self.times = list(times)
        self.returncode = returncode
        self.files = len(self.times) if files is None else files
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str]) -> RunResult:
        self.commands.append(list(command))
        folder = Path(command[-1]).parent
        for number in range(1, self.files + 1):
            (folder / f"{number:03d}.jpg").write_bytes(f"thumb{number}".encode())
        report = "".join(
            f"[Parsed_showinfo_1 @ 0x1] n: {n} pts: {n} pts_time:{t}   fmt:yuv420p\n"
            for n, t in enumerate(self.times)
        )
        return RunResult(self.returncode, "", report)


def run(store: LocalStore, runner: SlideRunner, *args: str) -> int:
    return cli.main(
        [LESSON, *args], store=store, runner=runner, env=DB, now=lambda: STAMP
    )


def test_writes_a_valid_index_and_its_thumbnails(store: LocalStore) -> None:
    assert run(store, SlideRunner()) == 0
    index = json.loads(store.read_bytes(INDEX))
    assert index == [
        {"t": 0.0, "thumb": "slides/001.jpg"},
        {"t": 5.0, "thumb": "slides/002.jpg"},
        {"t": 10.5, "thumb": "slides/003.jpg"},
    ]
    assert validate_slides(index).ok
    assert store.read_bytes(f"{LESSON}/slides/002.jpg") == b"thumb2"


def test_the_command_is_an_argument_list_with_320_px_thumbnails(
    store: LocalStore,
) -> None:
    runner = SlideRunner()
    assert run(store, runner, "--threshold", "0.5") == 0
    command = runner.commands[0]
    filters = command[command.index("-vf") + 1]
    assert (
        "gt(scene,0.5)" in filters
        and "scale=320:-2" in filters
        and "showinfo" in filters
    )
    assert command[-1].endswith("%03d.jpg")


@pytest.mark.parametrize(
    "runner",
    [SlideRunner(returncode=1), SlideRunner(times=(), files=0), SlideRunner(files=2)],
    ids=["ffmpeg-fails", "no-slides", "files-and-times-differ"],
)
def test_a_bad_result_writes_nothing(store: LocalStore, runner: SlideRunner) -> None:
    assert run(store, runner) == 2
    assert store.list_keys(LESSON) == [f"{LESSON}/720p.mp4"]


def test_a_rerun_keeps_the_old_index_and_removes_extra_thumbnails(
    store: LocalStore,
) -> None:
    assert run(store, SlideRunner()) == 0
    assert run(store, SlideRunner(times=(0,))) == 0
    assert run(store, SlideRunner(times=(0, 1))) == 0
    assert store.list_keys(f"{LESSON}/slides") == [
        f"{LESSON}/slides/001.jpg",
        f"{LESSON}/slides/002.jpg",
    ]
    trash = f".trash/{LESSON}/slides.{STAMP}"
    assert len(json.loads(store.read_bytes(f"{trash}/slides.json"))) == 3
    assert store.exists(f"{trash}/slides/003.jpg")
    assert len(json.loads(store.read_bytes(f"{trash}-2/slides.json"))) == 1


class FailingIndexWrite(LocalStore):
    fail = False

    def put_bytes(self, key: str, data: bytes) -> None:
        if self.fail and key == INDEX and b"001" in data and b"002" not in data:
            raise StorageError("disk full")
        super().put_bytes(key, data)


def test_a_failed_write_puts_the_old_slides_back(tmp_path: Path) -> None:
    store = FailingIndexWrite(tmp_path / "media")
    store.put_bytes(f"{LESSON}/720p.mp4", b"fake-video")
    assert run(store, SlideRunner()) == 0
    before = {key: store.read_bytes(key) for key in store.list_keys(LESSON)}
    store.fail = True
    assert run(store, SlideRunner(times=(0,))) == 2
    assert {key: store.read_bytes(key) for key in store.list_keys(LESSON)} == before


def test_published_or_missing_video_is_refused(
    store: LocalStore, tmp_path: Path
) -> None:
    runner = SlideRunner()
    assert run(LocalStore(tmp_path / "empty"), runner) == 2
    store.put_bytes(f"{LESSON}/lesson.json", b"{}")
    assert run(store, runner) == 2
    assert run(store, runner, "--dry-run") == 2
    assert runner.commands == []


def test_dry_run_runs_nothing(store: LocalStore) -> None:
    runner = SlideRunner()
    assert run(store, runner, "--dry-run") == 0
    assert runner.commands == [] and not store.exists(INDEX)


def test_switched_off_changes_nothing_and_default_is_on(store: LocalStore) -> None:
    runner = SlideRunner()
    off = {"FEATURE_SLIDE_INDEX": "false"}
    assert cli.main([LESSON], store=store, runner=runner, env=off) == 0
    assert runner.commands == []
    assert (
        cli.main(
            [LESSON], store=store, runner=runner, env={"FEATURE_SLIDE_INDEX": "maybe"}
        )
        == 2
    )
    assert step.enabled({})


def test_check_finds_a_missing_thumbnail(store: LocalStore) -> None:
    assert run(store, SlideRunner(), "--check") == 1
    assert run(store, SlideRunner()) == 0
    assert run(store, SlideRunner(), "--check") == 0
    store.delete(f"{LESSON}/slides/002.jpg")
    assert run(store, SlideRunner(), "--check") == 1


@pytest.mark.parametrize(
    "args", [["--threshold", "0"], ["--threshold", "x"], ["--nope"]]
)
def test_bad_options_are_refused(store: LocalStore, args: list[str]) -> None:
    assert run(store, SlideRunner(), *args) == 2


def test_config_file(store: LocalStore, tmp_path: Path) -> None:
    config = tmp_path / "slides.yaml"
    config.write_text(
        f"lesson: {LESSON}\nthreshold: 0.4\ndry-run: true\n", encoding="utf-8"
    )
    assert cli.main(["--config", str(config)], store=store, env=DB) == 0
    config.write_text("threshold: true\n", encoding="utf-8")
    assert cli.main([LESSON, "--config", str(config)], store=store, env=DB) == 2


@pytest.mark.parametrize(
    "content",
    [
        b"dry-run: true\ndry-run: false\n",  # the last value would switch the dry run off
        b"lesson: \xff\xfe\n",  # not UTF-8
        b"dry-run: !!bool s3cretvalue\n",  # the YAML loader itself fails
        b"check: !!timestamp s3cretvalue\n",
        b"s3cretvalue: true\n",  # a value pasted where a key goes
    ],
    ids=["repeated-key", "not-utf8", "bad-bool", "bad-timestamp", "unknown-key"],
)
def test_a_hostile_config_file_changes_nothing_and_shows_nothing_from_it(
    tmp_path: Path, content: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    media = LocalStore(tmp_path / "media")
    config = tmp_path / "step.yaml"
    config.write_bytes(content)
    assert cli.main([LESSON, "--config", str(config)], store=media, env=DB) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "config" in output.err.lower()
    assert not media.exists(f"{LESSON}/slides.json")


def test_an_unexpected_error_is_exit_2_without_its_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("s3cretvalue")

    monkeypatch.setattr(step, "refuse_unready", boom)
    media = LocalStore(tmp_path / "media")
    assert cli.main([LESSON, "--dry-run"], store=media, env=DB) == 2
    err = capsys.readouterr().err
    assert "s3cretvalue" not in err and "RuntimeError" in err


def test_a_storage_error_is_exit_2_without_its_text(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*args: object, **kwargs: object) -> bool:
        raise StorageError("PermissionError: /srv/secret-media/bucket-7/720p.mp4")

    monkeypatch.setattr(LocalStore, "exists", fail)
    assert cli.main([LESSON, "--dry-run"], store=store) == 2
    output = capsys.readouterr()
    assert "secret-media" not in output.out + output.err
    assert "bucket-7" not in output.out + output.err
    assert "media store" in output.err


def test_slides_are_audited_and_need_a_database(store: LocalStore, audit: Any) -> None:
    runner = SlideRunner()
    assert cli.main([LESSON], store=store, runner=runner, env={}) == 2
    assert audit.entries == []
    assert run(store, SlideRunner()) == 0
    (entry,) = audit.entries
    assert entry[1:3] == ("system:video-slides", "slides.start")

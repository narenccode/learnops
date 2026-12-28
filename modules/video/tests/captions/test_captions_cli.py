"""FR-V-04 command line: --dry-run, --check, --config (decision 0020) and the exit codes (OPS-05)."""

from pathlib import Path

import pytest
from model_interface.speech_providers import FakeSpeechProvider
from video.captions import cli
from media_storage.local import LocalStore

from captions_helpers import LESSON, reply, segment
from fake_ffmpeg import FakeRunner

GOOD_VTT = b"WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nhi\n"


def main(args: list[str], store: LocalStore, runner: FakeRunner,
         fake: FakeSpeechProvider | None = None) -> int:  # fmt: skip
    fake = fake or FakeSpeechProvider([reply([segment(0, 1, "hi")])])
    return cli.main(args, env={}, store=store, runner=runner, provider=fake)


def test_a_run_writes_both_files_and_says_they_are_drafts(store: LocalStore,
        runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    assert main([LESSON], store, runner) == 0
    assert store.exists(f"{LESSON}/transcript.en.json")
    assert store.exists(f"{LESSON}/captions.en.vtt")
    assert "draft" in capsys.readouterr().out


def test_dry_run_changes_nothing_and_calls_nothing(store: LocalStore, runner: FakeRunner,
        capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    store.put_bytes(f"{LESSON}/captions.en.vtt", b"old")
    fake = FakeSpeechProvider()
    assert main([LESSON, "--dry-run"], store, runner, fake) == 0
    assert runner.commands == [] and fake.calls == 0
    assert store.read_bytes(f"{LESSON}/captions.en.vtt") == b"old"
    assert ".trash/" in capsys.readouterr().out


def test_check_is_read_only_and_reports_problems(store: LocalStore, runner: FakeRunner,
        capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    assert main([LESSON, "--check"], store, runner) == 1
    assert "transcript.en.json" in capsys.readouterr().out
    assert main([LESSON], store, runner) == 0
    assert main([LESSON, "--check"], store, runner) == 0
    store.put_bytes(f"{LESSON}/captions.en.vtt", b"not captions")
    assert main([LESSON, "--check"], store, runner) == 1
    store.put_bytes(f"{LESSON}/captions.en.vtt", GOOD_VTT)
    store.put_bytes(f"{LESSON}/transcript.en.json", b'{"segments": "no"}')
    assert main([LESSON, "--check"], store, runner) == 1


def test_a_published_lesson_stops_run_and_dry_run_but_not_check(store: LocalStore,
        runner: FakeRunner) -> None:  # fmt: skip
    assert main([LESSON], store, runner) == 0
    store.put_bytes(f"{LESSON}/lesson.json", b"{}")
    assert main([LESSON], store, runner) == 2
    assert main([LESSON, "--dry-run"], store, runner) == 2
    assert main([LESSON, "--check"], store, runner) == 0


def test_a_failure_is_exit_2_with_a_clear_message(tmp_path: Path, runner: FakeRunner,
        capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    assert main([LESSON], LocalStore(tmp_path / "empty"), runner) == 2
    assert "720p.mp4" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [
        [],
        [LESSON, "--dry-run", "--check"],
        ["../outside"],
        [".trash/x"],
        [LESSON, "--nope"],
    ],
)
def test_bad_options_are_refused(
    store: LocalStore, runner: FakeRunner, args: list[str]
) -> None:
    assert main(args, store, runner) == 2


def test_config_file_gives_options_and_the_command_line_wins(store: LocalStore,
        runner: FakeRunner, tmp_path: Path) -> None:  # fmt: skip
    config = tmp_path / "captions.yaml"
    config.write_text(f"lesson: {LESSON}\ncheck: true\n", encoding="utf-8")
    assert (
        main(["--config", str(config)], store, runner) == 1
    )  # --check, nothing there yet
    config.write_text("lesson: courses/other/01-a/01-b\n", encoding="utf-8")
    assert main([LESSON, "--config", str(config)], store, runner) == 0


@pytest.mark.parametrize(
    "text", ["colour: red\n", "check: yes please\n", "- a list\n", "lesson: [1\n"]
)
def test_a_bad_config_file_is_refused(store: LocalStore, runner: FakeRunner, tmp_path: Path,
        text: str, capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    config = tmp_path / "captions.yaml"
    config.write_text(text, encoding="utf-8")
    assert main([LESSON, "--config", str(config)], store, runner) == 2
    assert "config" in capsys.readouterr().err.lower()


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
        store: LocalStore, runner: FakeRunner, tmp_path: Path, content: bytes,
        capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    config = tmp_path / "captions.yaml"
    config.write_bytes(content)
    fake = FakeSpeechProvider()
    assert main([LESSON, "--config", str(config)], store, runner, fake) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "config" in output.err.lower()
    assert fake.calls == 0 and not store.exists(f"{LESSON}/captions.en.vtt")


def test_an_unexpected_error_is_exit_2_without_its_text(store: LocalStore,
        runner: FakeRunner, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("s3cretvalue")

    monkeypatch.setattr(cli.step, "run", boom)
    assert main([LESSON], store, runner) == 2
    err = capsys.readouterr().err
    assert "s3cretvalue" not in err and "RuntimeError" in err


class Connection:
    """Stands for a database connection: the call logger only needs `execute`."""

    def execute(self, query: str, params: object = None) -> object:
        raise AssertionError("nothing is called in these tests")


def real_run(store: LocalStore, runner: FakeRunner, env: dict[str, str],
             connect: object = None) -> int:  # fmt: skip
    """A run that passes no provider, as the worker does: the logger must be set up by the command."""
    kwargs = {"connect": connect} if connect is not None else {}
    return cli.main([LESSON], env=env, store=store, runner=runner, **kwargs)  # type: ignore[arg-type]


def test_a_real_run_without_a_database_address_stops_before_any_work(store: LocalStore,
        runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    assert real_run(store, runner, env={}) == 2
    assert "VIDEO_DATABASE_URL" in capsys.readouterr().err
    assert runner.commands == []  # no audio was taken out


def test_a_database_that_is_down_stops_the_run_and_shows_only_the_error_type(store: LocalStore,
        runner: FakeRunner, capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    def down(url: str) -> object:
        raise ConnectionError("password=hunter2 host=db.example.invalid")

    env = {"VIDEO_DATABASE_URL": "postgresql://u:hunter2@db.example.invalid/x"}
    assert real_run(store, runner, env, connect=down) == 2
    shown = capsys.readouterr().err
    assert (
        "ConnectionError" in shown
        and "hunter2" not in shown
        and "db.example" not in shown
    )
    assert runner.commands == []


def test_a_real_run_logs_its_speech_calls_to_the_database(store: LocalStore,
        runner: FakeRunner) -> None:  # fmt: skip
    from model_interface import PostgresCallLogger
    from model_interface.call_log import get_call_logger

    real_run(
        store,
        runner,
        {"VIDEO_DATABASE_URL": "postgresql://x"},
        connect=lambda url: Connection(),
    )
    logger = get_call_logger()
    assert isinstance(logger, PostgresCallLogger)

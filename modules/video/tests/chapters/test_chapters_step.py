"""FR-V-05 (part): the chapters step, with the fake model provider only. No real model is called."""

import json
from pathlib import Path
from typing import Any

import pytest
from model_interface import ProviderUnavailable, get_call_logger
from model_interface.providers import get_provider

from video.chapters import cli, step
from video.chapters.step import TASK, model_inputs
from video.transcode.runner import RunResult
from media_storage.base import StorageError
from media_storage.local import LocalStore

LESSON = "courses/intro/01-basics/01-welcome"
SECRET_WORDS = "PRIVATE-SPOKEN-WORDS"
SEGMENTS = [  # deliberately out of order, with one blank segment (PRD B5.4 allows both)
    {"start": 30.0, "end": 55.0, "text": "Now we commit.", "words": []},
    {"start": 0.0, "end": 28.0, "text": f"Welcome. {SECRET_WORDS}", "words": []},
    {"start": 28.0, "end": 29.0, "text": "  ", "words": []},
]
GOOD = {
    "chapters": [
        {"start": 0, "end": 29.5, "title": "Welcome"},
        {"start": 29.5, "end": 55, "title": "Commits", "note": "dropped"},
    ]
}
OVERLAP = {
    "chapters": [
        {"start": 0, "end": 40, "title": "A"},
        {"start": 30, "end": 55, "title": "B"},
    ]
}
TOO_LONG = {"chapters": [{"start": 0, "end": 61, "title": "All"}]}
EMPTY: dict[str, list[Any]] = {"chapters": []}


def put_transcript(
    store: LocalStore, segments: list[dict[str, Any]], duration: float = 60.0
) -> None:
    meta = {
        "provider": "fake",
        "model": "fake-speech",
        "duration_s": duration,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    document = {"segments": segments, "meta": meta}
    store.put_bytes(f"{LESSON}/transcript.en.json", json.dumps(document).encode())


def answer(*outputs: Any, segments: list[Any] = SEGMENTS, limit: float = 60.0) -> Any:
    fake: Any = get_provider()
    fake.add_response(TASK, model_inputs(segments, limit), *outputs)
    return fake


def run(store: LocalStore, *args: str) -> int:
    return cli.main([LESSON, *args], store=store, now=lambda: "20261207T100000Z")


def written(store: LocalStore) -> Any:
    return json.loads(store.read_bytes(f"{LESSON}/chapters.json"))


def test_writes_valid_chapters_as_a_draft(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store, SEGMENTS)
    answer(GOOD)
    assert run(store) == 0
    assert written(store) == [
        {"start": 0, "end": 29.5, "title": "Welcome"},
        {"start": 29.5, "end": 55, "title": "Commits"},
    ]
    out = capsys.readouterr().out
    assert "AI draft" in out and "not reviewed by a mentor" in out
    assert [r.outcome for r in get_call_logger().records] == ["ok"]  # type: ignore[attr-defined]


def test_segments_are_sorted_and_blank_ones_left_out_before_sending() -> None:
    sent = model_inputs(SEGMENTS, 60.0)
    assert [s["start"] for s in sent["segments"]] == [0.0, 30.0]
    assert set(sent["segments"][0]) == {"start", "end", "text"}  # no word timings sent
    assert sent["duration_s"] == 60.0


@pytest.mark.parametrize(
    "segments",
    [[], [{"start": 0.0, "end": 1.0, "text": " ", "words": []}]],
    ids=["no-segments", "only-blank-text"],
)
def test_a_transcript_without_speech_stops_before_any_model_call(
    store: LocalStore, segments: list[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store, segments)
    fake: Any = get_provider()
    assert run(store) == 2
    assert fake.requests == []
    assert not store.exists(f"{LESSON}/chapters.json")
    error = capsys.readouterr().err
    assert (
        "no speech" in error and "Upload a recording with sound" in error
    )  # as for no audio track


@pytest.mark.parametrize(
    "content",
    [
        b"not json",
        b'{"segments": [{"start": 5, "end": 1, "text": "x", "words": []}],'
        b' "meta": {"provider": "fake", "model": "m", "duration_s": 9, "latency_ms": 1,'
        b' "cost_estimate": 0}}',
        b'{"segments": "x"}',
    ],
    ids=["not-json", "end-before-start", "wrong-shape"],
)
def test_a_bad_transcript_stops_before_any_model_call(
    store: LocalStore, content: bytes
) -> None:
    store.put_bytes(f"{LESSON}/transcript.en.json", content)
    fake: Any = get_provider()
    assert run(store) == 2
    assert fake.requests == []
    assert not store.exists(f"{LESSON}/chapters.json")


def test_a_missing_transcript_is_an_error(store: LocalStore) -> None:
    assert run(store) == 2


def test_broken_chapter_rules_get_one_more_run(store: LocalStore) -> None:
    put_transcript(store, SEGMENTS)
    fake = answer(OVERLAP, GOOD)
    assert run(store) == 0
    assert len(fake.requests) == 2
    assert written(store)[1]["title"] == "Commits"


@pytest.mark.parametrize(
    "bad", [OVERLAP, TOO_LONG, EMPTY], ids=["overlap", "past-the-end", "no-chapters"]
)
def test_broken_rules_twice_is_a_clear_error_and_the_old_file_stays(
    store: LocalStore, bad: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store, SEGMENTS)
    store.put_bytes(f"{LESSON}/chapters.json", b"[]")
    fake = answer(bad)
    assert run(store) == 2
    assert len(fake.requests) == 2
    assert store.read_bytes(f"{LESSON}/chapters.json") == b"[]"
    assert store.list_keys(".trash") == []
    err = capsys.readouterr().err
    assert "twice" in err and "Title" not in err


def test_duration_option_is_the_limit_instead_of_the_transcript(
    store: LocalStore,
) -> None:
    put_transcript(store, SEGMENTS, duration=120.0)
    fake = answer({"chapters": [{"start": 0, "end": 50, "title": "x"}]}, limit=50.0)
    assert run(store, "--duration-s", "50") == 0
    assert fake.requests[0].inputs["duration_s"] == 50.0


def test_output_that_breaks_the_schema_is_not_retried_a_second_time(
    store: LocalStore,
) -> None:
    # model.run already retries invalid JSON once; the step must not add a retry for that.
    put_transcript(store, SEGMENTS)
    fake = answer("not json")
    assert run(store) == 2
    assert len(fake.requests) == 2
    assert not store.exists(f"{LESSON}/chapters.json")


@pytest.mark.parametrize("mode", [[], ["--dry-run"]], ids=["run", "dry-run"])
def test_a_published_lesson_stops_before_any_model_call_and_changes_nothing(
    store: LocalStore, mode: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    # C-09: new AI chapters for a published lesson need the .pending/ approval flow (not built).
    put_transcript(store, SEGMENTS)
    store.put_bytes(f"{LESSON}/chapters.json", b"[]")
    store.put_bytes(f"{LESSON}/lesson.json", b"{}")
    before = {key: store.read_bytes(key) for key in store.list_keys("")}
    fake = answer(GOOD)
    assert run(store, *mode) == 2
    assert fake.requests == []
    assert {key: store.read_bytes(key) for key in store.list_keys("")} == before
    assert "lesson.json" in capsys.readouterr().err


def test_check_still_works_for_a_published_lesson(store: LocalStore) -> None:
    put_transcript(store, SEGMENTS)
    store.put_bytes(f"{LESSON}/chapters.json", json.dumps(GOOD["chapters"]).encode())
    store.put_bytes(f"{LESSON}/lesson.json", b"{}")
    before = store.list_keys("")
    assert run(store, "--check") == 0
    assert store.list_keys("") == before


def test_a_provider_failure_writes_nothing(store: LocalStore) -> None:
    put_transcript(store, SEGMENTS)
    fake = answer(GOOD)
    fake.fail_next(ProviderUnavailable("down"))
    assert run(store) == 2
    assert not store.exists(f"{LESSON}/chapters.json")


def test_a_rerun_overwrites_after_keeping_the_old_copy_in_trash(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store, SEGMENTS)
    store.put_bytes(
        f"{LESSON}/chapters.json", b'[{"start": 0, "end": 1, "title": "Old"}]'
    )
    answer(GOOD)
    assert run(store) == 0
    trash = f".trash/{LESSON}/chapters.20261207T100000Z.json"
    assert json.loads(store.read_bytes(trash))[0]["title"] == "Old"
    assert written(store)[0]["title"] == "Welcome"
    assert trash in capsys.readouterr().out  # the undo names the copy to move back


def test_two_reruns_in_the_same_second_keep_both_backups(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store, SEGMENTS)
    store.put_bytes(
        f"{LESSON}/chapters.json", b'[{"start": 0, "end": 1, "title": "Old"}]'
    )
    answer(GOOD, GOOD)
    assert run(store) == 0
    capsys.readouterr()
    assert run(store) == 0  # the same clock value as the first run
    first = f".trash/{LESSON}/chapters.20261207T100000Z.json"
    second = f".trash/{LESSON}/chapters.20261207T100000Z-2.json"
    assert json.loads(store.read_bytes(first))[0]["title"] == "Old"
    assert json.loads(store.read_bytes(second))[0]["title"] == "Welcome"
    assert second in capsys.readouterr().out


def test_dry_run_reads_the_transcript_but_calls_no_model_and_writes_nothing(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store, SEGMENTS)
    fake = answer(GOOD)
    assert run(store, "--dry-run") == 0
    assert fake.requests == []
    assert store.list_keys("") == [f"{LESSON}/transcript.en.json"]
    out = capsys.readouterr().out
    assert "2 segments" in out and SECRET_WORDS not in out


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (None, 1),
        (json.dumps(GOOD["chapters"]), 0),
        (json.dumps(OVERLAP["chapters"]), 1),
        (json.dumps(TOO_LONG["chapters"]), 1),
        ("{broken", 1),
    ],
    ids=["missing", "valid", "overlap", "past-the-end", "not-json"],
)
def test_check_is_read_only_and_reports_problems(
    store: LocalStore, content: str | None, code: int
) -> None:
    put_transcript(store, SEGMENTS)
    if content is not None:
        store.put_bytes(f"{LESSON}/chapters.json", content.encode())
    before = store.list_keys("")
    fake: Any = get_provider()
    assert run(store, "--check") == code
    assert fake.requests == [] and store.list_keys("") == before


def test_config_file_supplies_options_and_the_command_line_wins(
    store: LocalStore, tmp_path: Path
) -> None:
    put_transcript(store, SEGMENTS, duration=120.0)
    config = tmp_path / "chapters.yaml"
    config.write_text("duration-s: 50\ndry-run: true\n", encoding="utf-8")
    fake = answer({"chapters": [{"start": 0, "end": 40, "title": "x"}]}, limit=40.0)
    assert run(store, "--config", str(config)) == 0  # dry run from the file
    assert fake.requests == []
    config.write_text("duration-s: 50\n", encoding="utf-8")
    assert run(store, "--config", str(config), "--duration-s", "40") == 0
    assert fake.requests[0].inputs["duration_s"] == 40.0


@pytest.mark.parametrize(
    "text", ["colour: blue\n", "duration-s: soon\n", "- a list\n", "dry-run: 1\n"]
)
def test_a_bad_config_file_is_refused(
    store: LocalStore, tmp_path: Path, text: str
) -> None:
    config = tmp_path / "chapters.yaml"
    config.write_text(text, encoding="utf-8")
    assert run(store, "--config", str(config)) == 2


@pytest.mark.parametrize(
    "args",
    [["--dry-run", "--check"], ["--duration-s", "-1"], ["--duration-s", "nan"]],
)
def test_bad_options_are_refused(store: LocalStore, args: list[str]) -> None:
    assert run(store, *args) == 2


@pytest.mark.parametrize("lesson", [".trash/courses/x", "/abs/path", "../up"])
def test_a_lesson_outside_the_served_folders_is_refused(
    store: LocalStore, lesson: str
) -> None:
    assert cli.main([lesson], store=store) == 2


def test_outside_a_test_run_the_missing_model_connection_is_a_clear_error(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("LEARNOPS_ENV", "lab")
    monkeypatch.setenv("MODEL_ALLOW_FAKE", "false")
    monkeypatch.setenv("MODEL_PROVIDER", "local")
    monkeypatch.setenv(
        "VIDEO_DATABASE_URL", "postgresql://db.invalid/x"
    )  # a real run logs its calls
    put_transcript(store, SEGMENTS)

    class Connection:
        def close(self) -> None:
            pass

    code = cli.main(
        [LESSON],
        store=store,
        now=lambda: "20261207T100000Z",
        connect=lambda url: Connection(),
    )
    assert code == 2
    assert not store.exists(f"{LESSON}/chapters.json")
    err = capsys.readouterr().err
    assert "nothing was written" in err and SECRET_WORDS not in err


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
    store: LocalStore,
    tmp_path: Path,
    content: bytes,
    capsys: pytest.CaptureFixture[str],
) -> None:
    put_transcript(store, SEGMENTS)
    fake = answer(GOOD)
    config = tmp_path / "chapters.yaml"
    config.write_bytes(content)
    assert run(store, "--config", str(config)) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "config" in output.err.lower()
    assert fake.requests == [] and not store.exists(f"{LESSON}/chapters.json")


def test_an_unexpected_error_is_exit_2_without_its_text(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def boom(*args: object) -> None:
        raise RuntimeError("s3cretvalue")

    monkeypatch.setattr(step, "read_transcript", boom)
    assert run(store) == 2
    err = capsys.readouterr().err
    assert "s3cretvalue" not in err and "RuntimeError" in err


def test_a_storage_error_is_exit_2_without_its_text(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise StorageError("/srv/private/media/s3cretvalue")

    monkeypatch.setattr(step, "read_transcript", fail)
    assert run(store) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "storage settings" in output.err


class Probe:
    """ffprobe for a 720p.mp4 of the given length; returncode 1 is a file it cannot read."""

    def __init__(self, seconds: float, returncode: int = 0) -> None:
        streams = [
            {"codec_type": "video", "width": 1280, "height": 720, "codec_name": "h264"}
        ]
        out = json.dumps({"streams": streams, "format": {"duration": str(seconds)}})
        self.result = RunResult(returncode, out, "")

    def run(self, command: Any, timeout_seconds: float | None = None) -> RunResult:
        return self.result


@pytest.mark.parametrize(
    ("probe", "limit"),
    [
        (Probe(59.99), 59.99),  # the video is a little shorter than its sound
        (Probe(61.0), 60.0),  # never longer than the transcript
        (Probe(59.99, returncode=1), 60.0),  # unreadable: manifest reports it later
    ],
)
def test_the_video_length_limits_the_chapters(
    store: LocalStore, probe: Probe, limit: float
) -> None:
    put_transcript(store, SEGMENTS)
    store.put_bytes(f"{LESSON}/720p.mp4", b"video")
    chapters = {"chapters": [{"start": 0, "end": limit, "title": "All"}]}
    answer(chapters, limit=limit)

    assert (
        cli.main([LESSON], store=store, now=lambda: "20261207T100000Z", runner=probe)
        == 0
    )
    assert written(store)[-1]["end"] == limit

"""FR-V-06: the summary step, with the fake model provider only. No real model is called."""

import json
from pathlib import Path
from typing import Any

import model_interface as model
import pytest
from model_interface.providers import get_provider
from model_interface.registry import DEFAULT_REGISTRY

from video.storage.local import LocalStore
from video.summary import cli, step

LESSON = "courses/intro/01-basics/01-welcome"
TARGET = f"{LESSON}/summary.en.md"
WORDS = "PRIVATE-SPOKEN-WORDS"
SEGMENTS = [  # out of order, with one blank segment (PRD B5.4 allows both)
    {"start": 30.0, "end": 55.0, "text": "Now we commit.", "words": []},
    {"start": 0.0, "end": 28.0, "text": f"Welcome. {WORDS}", "words": []},
    {"start": 28.0, "end": 29.0, "text": "  ", "words": []},
]
GOOD = {"summary_md": "This lesson shows how to **commit**."}


def put_transcript(
    store: LocalStore, segments: list[dict[str, Any]] = SEGMENTS
) -> None:
    meta = {
        "provider": "fake",
        "model": "fake-speech",
        "duration_s": 60.0,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    document = {"segments": segments, "meta": meta}
    store.put_bytes(f"{LESSON}/transcript.en.json", json.dumps(document).encode())


def answer(*outputs: Any) -> Any:
    fake: Any = get_provider()
    fake.add_response(step.TASK, step.model_inputs(SEGMENTS), *outputs)
    return fake


def run(store: LocalStore, *args: str) -> int:
    return cli.main([LESSON, *args], store=store, now=lambda: "20261208T100000Z")


def test_writes_the_summary_as_a_draft(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    put_transcript(store)
    answer(GOOD)
    assert run(store) == 0
    assert store.read_bytes(TARGET) == (GOOD["summary_md"] + "\n").encode()
    out = capsys.readouterr().out
    assert "AI draft" in out and WORDS not in out


def test_only_sorted_spoken_segments_are_sent() -> None:
    sent = step.model_inputs(SEGMENTS)
    assert [s["start"] for s in sent["segments"]] == [0.0, 30.0]
    assert set(sent) == {"segments"}
    assert set(sent["segments"][0]) == {"start", "end", "text"}


def test_the_call_shape_agreed_for_video_summary() -> None:
    spec = step.task_spec()
    assert step.task_spec() is spec
    assert spec.name == "video_summary"
    assert spec.prompt.prompt_version == "video_summary/v1"
    assert spec.output_schema["required"] == ["summary_md"]
    assert spec.output_schema["properties"]["summary_md"]["maxLength"] == 4000
    assert DEFAULT_REGISTRY.names().count("video_summary") == 1
    with pytest.raises(model.DuplicateTask):
        model.register_task("video_summary", step.INPUT_SCHEMA, spec.output_schema)


def test_task_names_are_unique_with_the_chapters_task() -> None:
    from video.chapters import step as chapters

    chapters.task_spec()
    step.task_spec()
    names = DEFAULT_REGISTRY.names()
    assert len(names) == len(set(names))
    assert {"video_chapters", "video_summary"} <= set(names)


@pytest.mark.parametrize("bad", ["", "   ", "x" * 4001], ids=["empty", "blank", "long"])
def test_an_answer_that_breaks_the_shape_writes_nothing(
    store: LocalStore, bad: str
) -> None:
    put_transcript(store)
    answer({"summary_md": bad}, {"summary_md": bad})
    assert run(store) == 2
    assert not store.exists(TARGET)


@pytest.mark.parametrize("transcript", [None, b"not json", b"{}"])
def test_no_usable_transcript_stops_before_the_model(
    store: LocalStore, transcript: bytes | None
) -> None:
    if transcript is not None:
        store.put_bytes(f"{LESSON}/transcript.en.json", transcript)
    fake = answer(GOOD)
    assert run(store) == 2
    assert fake.requests == []


def test_a_published_lesson_is_not_changed(store: LocalStore) -> None:
    put_transcript(store)
    store.put_bytes(f"{LESSON}/lesson.json", b"{}")
    fake = answer(GOOD)
    assert run(store) == 2
    assert run(store, "--dry-run") == 2
    assert fake.requests == [] and not store.exists(TARGET)


def test_reruns_in_the_same_second_keep_every_backup(store: LocalStore) -> None:
    put_transcript(store)
    store.put_bytes(TARGET, b"first")
    answer(GOOD)
    assert run(store) == 0
    store.put_bytes(TARGET, b"second")
    answer(GOOD)
    assert run(store) == 0
    trash = f".trash/{LESSON}"
    assert store.read_bytes(f"{trash}/summary.en.20261208T100000Z.md") == b"first"
    assert store.read_bytes(f"{trash}/summary.en.20261208T100000Z-2.md") == b"second"


@pytest.mark.parametrize("value", [None, "", "false"])
def test_switched_off_by_default(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("FEATURE_SUMMARIES")
    else:
        monkeypatch.setenv("FEATURE_SUMMARIES", value)
    put_transcript(store)
    fake = answer(GOOD)
    assert run(store) == 0
    assert fake.requests == [] and not store.exists(TARGET)


def test_a_flag_that_is_not_true_or_false_is_refused(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FEATURE_SUMMARIES", "yes please")
    assert run(store) == 2


def test_dry_run_calls_and_changes_nothing(store: LocalStore) -> None:
    put_transcript(store)
    fake = answer(GOOD)
    assert run(store, "--dry-run") == 0
    assert fake.requests == [] and not store.exists(TARGET)


def test_check_is_read_only(store: LocalStore) -> None:
    assert run(store, "--check") == 1
    store.put_bytes(TARGET, b"A summary.\n")
    assert run(store, "--check") == 0
    store.put_bytes(TARGET, b"  \n")
    assert run(store, "--check") == 1


def test_config_file_and_bad_options(store: LocalStore, tmp_path: Path) -> None:
    put_transcript(store)
    config = tmp_path / "summary.yaml"
    config.write_text(f"lesson: {LESSON}\ndry-run: true\n", encoding="utf-8")
    assert cli.main(["--config", str(config)], store=store) == 0
    config.write_text("colour: red\n", encoding="utf-8")
    assert cli.main(["--config", str(config)], store=store) == 2
    for args in ([], ["../outside"], [".trash/x"], [LESSON, "--dry-run", "--check"]):
        assert cli.main(args, store=store) == 2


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
    put_transcript(store)
    fake = answer(GOOD)
    config = tmp_path / "summary.yaml"
    config.write_bytes(content)
    assert run(store, "--config", str(config)) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "config" in output.err.lower()
    assert fake.requests == [] and not store.exists(TARGET)


def test_an_unexpected_error_is_exit_2_without_its_text(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def boom(*args: object) -> None:
        raise RuntimeError("s3cretvalue")

    monkeypatch.setattr(step, "read_inputs", boom)
    assert run(store) == 2
    err = capsys.readouterr().err
    assert "s3cretvalue" not in err and "RuntimeError" in err

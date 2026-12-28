"""FR-V-05 (part), G-7: a long transcript is condensed so the chapters call fits the model's window
and the time budget. Fake model provider only; no real model is called and no real transcript is used."""

import json
from pathlib import Path
from typing import Any

import pytest
from model_interface import get_call_logger
from model_interface.providers import get_provider

from video.chapters import cli, step
from video.chapters.step import StepError, TASK, model_inputs
from media_storage.local import LocalStore

LESSON = "courses/intro/01-basics/01-welcome"
VARIABLE = "VIDEO_CHAPTERS_INPUT_BUDGET"
WORDS = " ".join(f"word{i}" for i in range(40))  # 40 words per segment


def lecture(
    minutes: int = 90, every_s: float = 6.0
) -> tuple[list[dict[str, Any]], float]:
    """Made-up speech: one 40-word segment every `every_s` seconds for `minutes` minutes."""
    duration = minutes * 60.0
    count = int(duration // every_s)
    segments = [
        {
            "start": i * every_s,
            "end": i * every_s + every_s - 0.5,
            "text": f"s{i} {WORDS}",
            "words": [],
        }
        for i in range(count)
    ]
    return segments, duration


def test_a_transcript_that_fits_is_sent_unchanged() -> None:
    segments, duration = lecture(minutes=3)
    sent = model_inputs(segments, duration, budget=20_000)["segments"]
    assert [(s["start"], s["end"], s["text"]) for s in sent] == [
        (s["start"], s["end"], s["text"]) for s in segments
    ]


def test_a_90_minute_transcript_is_cut_to_the_budget() -> None:
    segments, duration = lecture()
    assert (
        step.estimate_tokens(model_inputs(segments, duration, budget=10**9)["segments"])
        > 20_000
    )
    for budget in (4_000, 20_000):
        sent = model_inputs(segments, duration, budget=budget)["segments"]
        assert step.estimate_tokens(sent) <= budget
        assert len(sent) > 1


def test_the_blocks_cover_the_lecture_in_order_without_overlap() -> None:
    segments, duration = lecture()
    sent = model_inputs(segments, duration, budget=4_000)["segments"]
    assert sent[0]["start"] == segments[0]["start"]
    assert sent[-1]["end"] == segments[-1]["end"]
    for block in sent:
        assert block["start"] < block["end"]
    for before, after in zip(sent, sent[1:], strict=False):
        assert before["end"] <= after["start"]


def test_a_block_keeps_only_its_first_words() -> None:
    segments, duration = lecture()
    sent = model_inputs(segments, duration, budget=4_000)["segments"]
    for block in sent:
        assert len(block["text"].split()) <= step.WORDS_PER_BLOCK
    assert sent[0]["text"].startswith("s0 word0 word1")


def test_condensing_is_deterministic_and_leaves_the_input_alone() -> None:
    segments, duration = lecture()
    before = json.dumps(segments)
    first = model_inputs(segments, duration, budget=4_000)
    assert first == model_inputs(segments, duration, budget=4_000)
    assert json.dumps(segments) == before


def test_blank_segments_do_not_count_and_a_lecture_without_speech_is_still_refused() -> (
    None
):
    blanks = [{"start": 0.0, "end": 5.0, "text": "  ", "words": []}]
    with pytest.raises(StepError):
        model_inputs(blanks, 5.0, budget=4_000)


def test_the_budget_has_a_default_and_comes_from_the_setting() -> None:
    assert (
        step.input_budget({}) == 4_000
    )  # G-7 was met only at this budget on the CPU lab
    assert (
        step.input_budget({VARIABLE: ""}) == 4_000
    )  # Compose passes an empty value when unset
    assert step.input_budget({VARIABLE: " 20000 "}) == 20_000


@pytest.mark.parametrize("value", ["abc", "0", "-5", "499", "1.5", "4e3"])
def test_an_unusable_budget_is_refused_in_words(value: str) -> None:
    with pytest.raises(StepError) as refused:
        step.input_budget({VARIABLE: value})
    assert VARIABLE in str(refused.value)


def put_transcript(
    store: LocalStore, segments: list[dict[str, Any]], duration: float
) -> None:
    meta = {
        "provider": "fake",
        "model": "fake-speech",
        "duration_s": duration,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    store.put_bytes(
        f"{LESSON}/transcript.en.json",
        json.dumps({"segments": segments, "meta": meta}).encode(),
    )


def test_condensed_chapters_are_checked_and_written_like_any_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = LocalStore(tmp_path)
    segments, duration = lecture()
    put_transcript(store, segments, duration)
    monkeypatch.setenv(VARIABLE, "4000")
    fake: Any = get_provider()
    good = {
        "chapters": [
            {"start": 0, "end": 2_700, "title": "First half"},
            {"start": 2_700, "end": 5_400, "title": "Second half"},
        ]
    }
    # The fake answers only for exactly the condensed input, so this also proves what was sent.
    fake.add_response(TASK, model_inputs(segments, duration, budget=4_000), good)
    code = cli.main([LESSON], store=store, now=lambda: "20261222T100000Z")
    assert code == 0
    written = json.loads(store.read_bytes(f"{LESSON}/chapters.json"))
    assert [c["title"] for c in written] == ["First half", "Second half"]
    assert get_call_logger() is not None


def test_the_dry_run_says_when_the_input_was_condensed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = LocalStore(tmp_path)
    segments, duration = lecture()
    put_transcript(store, segments, duration)
    monkeypatch.setenv(VARIABLE, "4000")
    assert (
        cli.main([LESSON, "--dry-run"], store=store, now=lambda: "20261222T100000Z")
        == 0
    )
    out = capsys.readouterr().out
    assert "condensed" in out
    assert VARIABLE in out


def test_the_dry_run_of_a_short_lesson_does_not_mention_condensing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = LocalStore(tmp_path)
    segments, duration = lecture(minutes=2)
    put_transcript(store, segments, duration)
    assert (
        cli.main([LESSON, "--dry-run"], store=store, now=lambda: "20261222T100000Z")
        == 0
    )
    assert "condensed" not in capsys.readouterr().out


def test_the_worker_passes_the_budget_to_the_chapters_step_only() -> None:
    """The pipeline starts each step with a filtered environment. Without this the setting never
    reached the step on the lab and the default was used (G-7 re-run, 22 Dec)."""
    from video.jobs.pipeline import step_env

    env = {VARIABLE: "4000", "PATH": "/bin"}
    assert step_env("chapters", env)[VARIABLE] == "4000"
    assert VARIABLE not in step_env("transcode", env)
    assert VARIABLE not in step_env("summary", env)

"""FR-V-06 (part), G-7: a long transcript is condensed so the summary call fits the model's window
(the same way as the chapters step). Made-up speech only; no model is called."""

import json
from pathlib import Path
from typing import Any

import pytest
from media_storage.local import LocalStore

from video.chapters import step as chapters
from video.jobs.pipeline import step_env
from video.summary import cli, step

LESSON = "courses/intro/01-basics/01-welcome"
VARIABLE = "VIDEO_SUMMARY_INPUT_BUDGET"
WORDS = " ".join(f"word{i}" for i in range(40))


def lecture(minutes: int = 90, every_s: float = 6.0) -> list[dict[str, Any]]:
    count = int(minutes * 60 // every_s)
    return [
        {
            "start": i * every_s,
            "end": i * every_s + every_s - 0.5,
            "text": f"s{i} {WORDS}",
            "words": [],
        }
        for i in range(count)
    ]


def test_a_short_transcript_is_sent_unchanged() -> None:
    segments = lecture(minutes=3)
    sent = step.model_inputs(segments, budget=20_000)["segments"]
    assert [(s["start"], s["end"], s["text"]) for s in sent] == [
        (s["start"], s["end"], s["text"]) for s in segments
    ]


def test_a_90_minute_transcript_is_cut_to_the_budget() -> None:
    segments = lecture()
    whole = step.model_inputs(segments, budget=10**9)["segments"]
    assert chapters.estimate_tokens(whole) > 20_000
    for budget in (4_000, 20_000):
        inputs = step.model_inputs(segments, budget=budget)
        assert list(inputs) == [
            "segments"
        ]  # the call's input schema allows nothing else
        assert chapters.estimate_tokens(inputs["segments"]) <= budget
        assert 1 < len(inputs["segments"]) < len(segments)


def test_the_budget_is_read_from_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(VARIABLE, raising=False)
    assert step.input_budget() == 20_000
    monkeypatch.setenv(VARIABLE, "")
    assert step.input_budget() == 20_000
    monkeypatch.setenv(VARIABLE, "4000")
    assert step.input_budget() == 4_000
    sent = step.model_inputs(lecture())["segments"]
    assert chapters.estimate_tokens(sent) <= 4_000


def test_the_chapters_setting_does_not_change_the_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VIDEO_CHAPTERS_INPUT_BUDGET", "1000")
    monkeypatch.delenv(VARIABLE, raising=False)
    assert step.input_budget() == 20_000


@pytest.mark.parametrize("value", ["abc", "-5", "499", "4000.5", "４０００"])
def test_a_bad_setting_stops_the_step_and_names_the_setting(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(VARIABLE, value)
    with pytest.raises(step.StepError) as error:
        step.input_budget()
    assert VARIABLE in str(error.value)


def test_the_worker_passes_the_budget_to_the_summary_step_only() -> None:
    """The worker starts each step with a filtered environment (the chapters budget was lost that way)."""
    env = {VARIABLE: "4000", "PATH": "/bin"}
    assert step_env("summary", env)[VARIABLE] == "4000"
    for other in ("chapters", "transcribe", "transcode", "slides", "manifest"):
        assert VARIABLE not in step_env(other, env)


def test_the_dry_run_says_when_the_input_was_condensed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = LocalStore(tmp_path)
    meta = {
        "provider": "fake",
        "model": "fake-speech",
        "duration_s": 5400.0,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    store.put_bytes(
        f"{LESSON}/transcript.en.json",
        json.dumps({"segments": lecture(), "meta": meta}).encode(),
    )
    monkeypatch.setenv(VARIABLE, "4000")
    monkeypatch.setenv("FEATURE_SUMMARIES", "true")
    assert (
        cli.main([LESSON, "--dry-run"], store=store, now=lambda: "20261222T100000Z")
        == 0
    )
    out = capsys.readouterr().out
    assert "condensed" in out
    assert VARIABLE in out

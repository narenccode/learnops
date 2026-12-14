"""Helpers for the captions tests. A unique module name, not conftest: two test folders each
have a conftest.py, so "from conftest import" picks whichever was loaded first."""

from typing import Any

from model_interface.speech_providers import SpeechReply

LESSON = "courses/demo-course/01-setup/02-install-python"


def reply(segments: list[dict[str, Any]], duration_s: float = 60.0) -> SpeechReply:
    return SpeechReply(segments, "fake-speech", duration_s, 0.0)


def segment(start: float, end: float, text: str, words: bool = True) -> dict[str, Any]:
    """A segment whose words share its time evenly (or no words at all)."""
    tokens = text.split()
    step = (end - start) / max(len(tokens), 1)
    timed = [
        {"start": start + i * step, "end": start + (i + 1) * step, "word": token}
        for i, token in enumerate(tokens)
    ]
    return {"start": start, "end": end, "text": text, "words": timed if words else []}

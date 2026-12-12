"""Contract test for the video_chapters call shape (FR-V-05, B5.1, B6.2).

The call shape is **decided by owner and peer** (7 December 2026): proposed by the peer, who owns
libs/model_interface, and agreed by the Video owner with clarifications. Record and links:
docs/traceability.md, "Video chapters step". The file is checked against contracts/chapters.v1.schema.json itself, not through the
libs/contracts helpers the step uses, so a drift between the two would show here.
"""

import json
from pathlib import Path
from typing import Any

import model_interface as model
import pytest
from jsonschema import Draft202012Validator
from model_interface.providers import get_provider
from model_interface.registry import DEFAULT_REGISTRY

from video.chapters import cli, step
from media_storage.local import LocalStore

REPO = Path(__file__).resolve().parents[4]
SCHEMA = json.loads(
    (REPO / "contracts" / "chapters.v1.schema.json").read_text(encoding="utf-8")
)
LESSON = "courses/intro/01-basics/02-branches"
SEGMENTS = [
    {"start": 0.0, "end": 40.0, "text": "What a branch is.", "words": []},
    {"start": 40.0, "end": 90.0, "text": "Merging two branches.", "words": []},
]
ANSWER = {
    "chapters": [
        {"start": 0, "end": 40, "title": "What a branch is"},
        {"start": 40, "end": 90.5, "title": "Merging"},
    ]
}


def test_video_chapters_is_registered_once_under_its_name() -> None:
    spec = step.task_spec()
    assert step.task_spec() is spec  # a second call does not register again
    assert model.get_task("video_chapters") is spec
    assert DEFAULT_REGISTRY.names().count("video_chapters") == 1
    assert spec.prompt.prompt_version == "video_chapters/v1"
    with pytest.raises(model.DuplicateTask):
        model.register_task("video_chapters", step.INPUT_SCHEMA, spec.output_schema)


def test_the_written_file_matches_the_chapters_contract(tmp_path: Path) -> None:
    store = LocalStore(tmp_path / "media")
    meta = {
        "provider": "fake",
        "model": "fake-speech",
        "duration_s": 91.0,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    transcript = {"segments": SEGMENTS, "meta": meta}
    store.put_bytes(f"{LESSON}/transcript.en.json", json.dumps(transcript).encode())
    fake: Any = get_provider()
    fake.add_response(step.TASK, step.model_inputs(SEGMENTS, 91.0), ANSWER)

    assert cli.main([LESSON], store=store) == 0

    assert len(fake.requests) == 1
    assert fake.requests[0].task == "video_chapters"
    written = json.loads(store.read_bytes(f"{LESSON}/chapters.json"))
    Draft202012Validator.check_schema(SCHEMA)
    assert list(Draft202012Validator(SCHEMA).iter_errors(written)) == []
    assert written == ANSWER["chapters"]

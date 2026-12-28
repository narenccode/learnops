"""Run inside the built Video image by test_video_image.py, never by pytest on the host.

It starts each job step the way the worker does, then runs one step (chapters) to a written file with
the fake model provider. The steps that need ffmpeg find the build in the image but have no real video here.
"""

import json
import os
from pathlib import Path

import model_interface as model
from model_interface.providers import get_provider

from video.chapters import cli, step
from video.jobs.pipeline import PIPELINE, Lesson, StepFailed, Steps

root = Path(os.environ["MEDIA_ROOT"])
lesson = Lesson("1", "intro", "01-a/01-b", "T", "iss", "1", "raw/a.mp4")
steps = Steps(os.environ, root, 120)
for name in PIPELINE:
    try:
        print("STEP", name, steps(name, lesson))
    except StepFailed as error:
        print("STEP", name, "failed:", error)

folder = root / "courses/intro/01-a/01-b"
folder.mkdir(parents=True, exist_ok=True)
segments = [{"start": 0.0, "end": 9.0, "text": "Hello.", "words": []}]
meta = {
    "provider": "fake",
    "model": "fake",
    "duration_s": 10.0,
    "latency_ms": 1,
    "cost_estimate": 0.0,
}
(folder / "transcript.en.json").write_text(
    json.dumps({"segments": segments, "meta": meta})
)
step.task_spec()
get_provider().add_response(  # type: ignore[attr-defined]
    step.TASK,
    step.model_inputs(segments, 10.0),
    {"chapters": [{"start": 0, "end": 9, "title": "Hello"}]},
)
assert cli.main(["courses/intro/01-a/01-b"]) == 0
print("CHAPTERS", (folder / "chapters.json").read_text().replace("\n", ""))
print("MODEL", model.__name__)

"""OPS-10: the built image can start the worker's modules and run a job step.

Builds the image, so it runs only when asked: set DOCKER_IMAGE_TESTS=1 (needs Docker).
"""

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
TAG = "learnops-video:image-test"

pytestmark = pytest.mark.skipif(
    os.environ.get("DOCKER_IMAGE_TESTS") != "1", reason="DOCKER_IMAGE_TESTS is not 1"
)


def docker(*args: str, stdin: str | None = None) -> str:
    done = subprocess.run(
        ["docker", *args], cwd=REPO, input=stdin, capture_output=True, text=True,
        encoding="utf-8", timeout=900, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-3000:]
    return done.stdout


def test_the_image_starts_the_worker_and_runs_its_steps() -> None:
    docker("build", "-q", "-f", "modules/video/Dockerfile", "-t", TAG, ".")
    # The worker module and everything its poll imports.
    docker(
        "run",
        "--rm",
        TAG,
        "python",
        "-c",
        "import video.worker, video.jobs.poll, video.jobs.runner, video.jobs.store, psycopg",
    )
    check = (REPO / "modules/video/tests/image_check.py").read_text(encoding="utf-8")
    out = docker(
        "run", "--rm", "-i", "--network", "none",
        "-e", "MEDIA_STORAGE=local", "-e", "MEDIA_ROOT=/tmp/media",
        "-e", "MODEL_PROVIDER=fake", "-e", "MODEL_ALLOW_FAKE=true", "-e", "LEARNOPS_ENV=test",
        "-e", "FEATURE_SUMMARIES=true", TAG, "python", "-", stdin=check,
    )  # fmt: skip
    steps = [line for line in out.splitlines() if line.startswith("STEP ")]
    assert len(steps) == 6, out
    # A missing library or schema shows as an import error or a step's "unexpected error".
    assert not [line for line in steps if "unexpected" in line], out
    assert "No module named" not in out and "/contracts" not in out, out
    assert '"title": "Hello"' in out, out
